-- Queries on Claims, looked up by name; each repository method runs one of
-- these or one transaction of them. A gate prepares every one of them against
-- the migrated schema.

-- name: upsert_adjuster
INSERT INTO adjusters (sub, display_name, created_at, updated_at)
VALUES (:sub, :display_name, :at, :at)
ON CONFLICT (sub) DO UPDATE
    SET display_name = excluded.display_name, updated_at = excluded.updated_at;

-- name: next_claim_number
-- The row stays locked until the transaction ends, so numbers have no gaps.
INSERT INTO claim_number_counters AS counters (year, last_value)
VALUES (:year, 1)
ON CONFLICT (year) DO UPDATE
    SET last_value = counters.last_value + 1
RETURNING last_value;

-- name: lock_losses
-- Until the transaction ends, nobody else looks for a Likely Duplicate by the loss
-- typed for this Claim or by the given one. So of two Claims stored at once, the
-- second sees the first. Always in one order, or two of these could deadlock.
WITH losses AS (
    SELECT
        max(normalised) FILTER (WHERE field_key = 'policy_number')
            AS policy_number,
        (max(normalised) FILTER (WHERE field_key = 'date_of_loss'))::date
            AS date_of_loss
    FROM field_values
    WHERE claim_id = :claim_id AND origin = 'form'
    UNION ALL
    SELECT
        :policy_number::text AS policy_number,
        :date_of_loss::date AS date_of_loss
),

hashed AS (
    SELECT DISTINCT hashtextextended(policy_number || date_of_loss::text, 0) AS loss
    FROM losses
    WHERE policy_number IS NOT NULL AND date_of_loss IS NOT NULL
    ORDER BY loss
)

-- As text, because the Data API can't return the function's void.
SELECT pg_advisory_xact_lock(hashed.loss)::text AS locked
FROM hashed;

-- name: insert_claim
-- Its Likely Duplicate is the first Claim opened with the same two values, if any.
INSERT INTO
    claims (
        id, claim_number, state, opened_via, opening_key, assignee_sub,
        policy_number, date_of_loss, opened_at, updated_at, likely_duplicate_of
    )
VALUES (
    :id, :claim_number, :state, :opened_via, :opening_key, :assignee_sub,
    :policy_number, :date_of_loss, :opened_at, :opened_at,
    (
        SELECT others.id
        FROM claims AS others
        WHERE
            others.policy_number = :policy_number
            AND others.date_of_loss = :date_of_loss
        ORDER BY others.opened_at, others.id
        LIMIT 1
    )
);

-- name: insert_entered_value
INSERT INTO field_values (claim_id, origin, field_key, raw, normalised)
VALUES (:claim_id, 'form', :field_key, :raw, :normalised);

-- name: find_claim_id_by_opening_key
SELECT id FROM claims
WHERE opening_key = :opening_key;

-- name: find_claim
-- Its Likely Duplicate's assignee is whoever opened that one: nothing reassigns
-- Claims yet.
SELECT
    claims.id,
    claims.claim_number,
    claims.state,
    claims.opened_via,
    claims.assignee_sub,
    claims.opened_at,
    claims.current_proof_of_loss_id,
    documents.s3_version_id,
    documents.extraction_failure,
    documents.redaction_failed,
    claims.duplicate_acknowledged_at,
    duplicates.claim_number AS duplicate_number,
    openers.display_name AS duplicate_opened_by,
    coalesce(reviewed.value, policyholder.normalised) AS policyholder_name
FROM claims
LEFT JOIN proof_of_loss_documents AS documents
    ON claims.current_proof_of_loss_id = documents.id
LEFT JOIN field_values AS policyholder
    ON
        claims.current_proof_of_loss_id = policyholder.proof_of_loss_id
        AND policyholder.field_key = 'policyholder_name'
LEFT JOIN review_decisions AS reviewed
    ON
        claims.id = reviewed.claim_id
        AND reviewed.field_key = 'policyholder_name'
LEFT JOIN claims AS duplicates
    ON claims.likely_duplicate_of = duplicates.id
LEFT JOIN adjusters AS openers
    ON duplicates.assignee_sub = openers.sub
WHERE claims.id = :id;

-- name: list_assigned_claims
SELECT
    claims.id,
    claims.claim_number,
    claims.state,
    claims.opened_via,
    claims.assignee_sub,
    claims.opened_at,
    claims.current_proof_of_loss_id,
    documents.s3_version_id,
    documents.extraction_failure,
    documents.redaction_failed,
    claims.duplicate_acknowledged_at,
    duplicates.claim_number AS duplicate_number,
    openers.display_name AS duplicate_opened_by,
    coalesce(reviewed.value, policyholder.normalised) AS policyholder_name
FROM claims
LEFT JOIN proof_of_loss_documents AS documents
    ON claims.current_proof_of_loss_id = documents.id
LEFT JOIN field_values AS policyholder
    ON
        claims.current_proof_of_loss_id = policyholder.proof_of_loss_id
        AND policyholder.field_key = 'policyholder_name'
LEFT JOIN review_decisions AS reviewed
    ON
        claims.id = reviewed.claim_id
        AND reviewed.field_key = 'policyholder_name'
LEFT JOIN claims AS duplicates
    ON claims.likely_duplicate_of = duplicates.id
LEFT JOIN adjusters AS openers
    ON duplicates.assignee_sub = openers.sub
WHERE
    claims.assignee_sub = :assignee_sub
    AND (:before::uuid IS NULL OR claims.id < :before::uuid)
ORDER BY claims.id DESC
LIMIT :limit;

-- name: insert_upload
-- The upload and the Claim's pointer to it, in one step: the two refer to each other.
WITH granted AS (
    INSERT INTO
        proof_of_loss_documents (
            id, claim_id, status, s3_key, granted_at
        )
    VALUES (:id, :claim_id, 'granted', :s3_key, :at)
    RETURNING id, claim_id
)

UPDATE claims
SET current_proof_of_loss_id = granted.id, updated_at = :at
FROM granted
WHERE claims.id = granted.claim_id;

-- name: receive_upload
-- One row for the run that takes the document in, none for any other. The Claim is
-- locked first, so of two runs at once the second sees what the first one did.
WITH waiting AS (
    SELECT id FROM claims
    WHERE
        id = :claim_id
        AND current_proof_of_loss_id = :upload_id
        AND state = 'opened'
    FOR UPDATE
),

received AS (
    UPDATE proof_of_loss_documents
    SET
        status = 'received',
        s3_version_id = :version_id,
        s3_etag = :etag,
        execution_arn = :execution_arn,
        received_at = :at
    FROM waiting
    WHERE
        proof_of_loss_documents.id = :upload_id
        AND proof_of_loss_documents.claim_id = waiting.id
        AND proof_of_loss_documents.status = 'granted'
    RETURNING proof_of_loss_documents.claim_id
)

UPDATE claims
SET state = 'extracting', updated_at = :at
FROM received
WHERE claims.id = received.claim_id
RETURNING claims.id;

-- name: find_received_upload
SELECT documents.id
FROM proof_of_loss_documents AS documents
INNER JOIN claims ON documents.id = claims.current_proof_of_loss_id
WHERE
    documents.id = :upload_id
    AND documents.claim_id = :claim_id
    AND documents.execution_arn = :execution_arn;

-- name: record_extraction
-- One row when the Claim begins to wait for its Review; none when the upload no
-- longer counts or was recorded before. The Claim's own values here are still those
-- typed in the form, so its Likely Duplicate matches either those or the read ones.
-- Never a Claim that already points at this one, here or below: one of a pair is told.
WITH claim AS (
    UPDATE claims
    SET
        state = 'awaiting_review',
        policy_number = coalesce(policy_number, :policy_number),
        date_of_loss = coalesce(date_of_loss, :date_of_loss),
        likely_duplicate_of = (
            SELECT others.id
            FROM claims AS others
            WHERE
                others.id != claims.id
                AND others.likely_duplicate_of IS DISTINCT FROM claims.id
                AND (
                    (
                        others.policy_number = claims.policy_number
                        AND others.date_of_loss = claims.date_of_loss
                    )
                    OR (
                        others.policy_number = :policy_number
                        AND others.date_of_loss = :date_of_loss
                    )
                )
            ORDER BY others.opened_at, others.id
            LIMIT 1
        ),
        updated_at = :at
    WHERE
        id = :claim_id
        AND current_proof_of_loss_id = :upload_id
        AND state = 'extracting'
    RETURNING id, current_proof_of_loss_id
),

stored AS (
    INSERT INTO
        field_values (
            claim_id,
            origin,
            proof_of_loss_id,
            field_key,
            raw,
            normalised,
            confidence,
            boxes
        )
    SELECT
        claim.id,
        'extraction' AS origin,
        claim.current_proof_of_loss_id,
        field.field_key,
        field.raw,
        field.normalised,
        field.confidence,
        field.boxes
    FROM claim
    CROSS JOIN
        jsonb_to_recordset(:fields::jsonb)
            AS field (
                field_key text,
                raw text,
                normalised text,
                confidence numeric,
                boxes jsonb
            )
)

UPDATE proof_of_loss_documents
SET
    extracted_at = :at,
    extraction_failure = :extraction_failure,
    redacted_key = :redacted_key,
    pii_entity_counts = :pii_entity_counts::jsonb,
    redaction_failed = :has_redaction_failed,
    task_token = :task_token
FROM claim
WHERE proof_of_loss_documents.id = claim.current_proof_of_loss_id
RETURNING proof_of_loss_documents.id;

-- name: replace_task_token
-- Each try of the waiting step has a token of its own, and only the last one works.
UPDATE proof_of_loss_documents
SET task_token = :task_token
FROM claims
WHERE
    claims.id = :claim_id
    AND claims.current_proof_of_loss_id = :upload_id
    AND claims.state = 'awaiting_review'
    AND proof_of_loss_documents.id = claims.current_proof_of_loss_id
RETURNING proof_of_loss_documents.id;

-- name: lock_replaceable_claim
SELECT id FROM claims
WHERE id = :claim_id AND state IN ('opened', 'awaiting_review')
FOR UPDATE;

-- name: supersede_uploads
-- Every superseded upload of the Claim, those of earlier times included: a run that
-- waits for one of them keeps its token here until it has been told.
UPDATE proof_of_loss_documents
SET status = 'superseded', superseded_at = coalesce(superseded_at, :at)
WHERE claim_id = :claim_id
RETURNING task_token, extracted_at;

-- name: reopen_claim
-- Back to what the form said, or to nothing: the rest came from the old document.
WITH typed AS (
    SELECT
        max(normalised) FILTER (WHERE field_key = 'policy_number')
            AS policy_number,
        (max(normalised) FILTER (WHERE field_key = 'date_of_loss'))::date
            AS date_of_loss
    FROM field_values
    WHERE claim_id = :claim_id AND origin = 'form'
),

first_match AS (
    SELECT others.id
    FROM claims AS others
    INNER JOIN typed
        ON
            others.policy_number = typed.policy_number
            AND others.date_of_loss = typed.date_of_loss
    WHERE
        others.id != :claim_id
        AND others.likely_duplicate_of IS DISTINCT FROM :claim_id
    ORDER BY others.opened_at, others.id
    LIMIT 1
)

UPDATE claims
SET
    state = 'opened',
    policy_number = typed.policy_number,
    date_of_loss = typed.date_of_loss,
    likely_duplicate_of = (SELECT first_match.id FROM first_match),
    updated_at = :at
FROM typed
WHERE claims.id = :claim_id;

-- name: finish_review
-- The run that waited, in one row; none when the Claim doesn't wait for this Review.
-- The Claim is locked first, so of two Reviews at once the second finds nothing.
WITH waiting AS (
    SELECT
        id,
        current_proof_of_loss_id
    FROM claims
    WHERE
        id = :claim_id
        AND current_proof_of_loss_id IS NOT DISTINCT FROM :upload_id::uuid
        AND state = 'awaiting_review'
    FOR UPDATE
),

decided AS (
    INSERT INTO
        review_decisions (
            claim_id, field_key, decision, value, value_origin, decided_at
        )
    SELECT
        waiting.id,
        field.field_key,
        field.decision,
        field.value,
        field.value_origin,
        :at AS decided_at
    FROM waiting
    CROSS JOIN
        jsonb_to_recordset(:decisions::jsonb)
            AS field (
                field_key text,
                decision text,
                value text,
                value_origin text
            )
)

UPDATE claims
SET
    state = 'reviewed',
    policy_number = :policy_number,
    date_of_loss = :date_of_loss,
    duplicate_acknowledged_at = CASE
        WHEN :is_duplicate_acknowledged::boolean THEN :at::timestamptz
    END,
    reviewed_at = :at,
    updated_at = :at
FROM waiting
LEFT JOIN proof_of_loss_documents AS documents
    ON waiting.current_proof_of_loss_id = documents.id
WHERE claims.id = waiting.id
RETURNING documents.task_token, documents.extracted_at;

-- name: forget_task_token
UPDATE proof_of_loss_documents
SET task_token = NULL
WHERE claim_id = :claim_id AND task_token = :task_token;

-- name: list_review_decisions
SELECT
    field_key,
    decision,
    value,
    value_origin
FROM review_decisions
WHERE claim_id = :claim_id;

-- name: list_field_values
SELECT
    field_values.field_key,
    field_values.origin,
    field_values.raw,
    field_values.normalised,
    field_values.confidence,
    field_values.boxes
FROM field_values
INNER JOIN claims ON field_values.claim_id = claims.id
WHERE
    claims.id = :claim_id
    AND (
        field_values.proof_of_loss_id IS NULL
        OR field_values.proof_of_loss_id = claims.current_proof_of_loss_id
    );

-- name: list_claims_opened_before
SELECT id FROM claims
WHERE assignee_sub = :assignee_sub AND opened_at < :moment
ORDER BY id;

-- name: list_unfinished_runs
-- Those that wait for a Review hold a token; one that still reads has none yet.
SELECT documents.execution_arn
FROM proof_of_loss_documents AS documents
INNER JOIN claims ON documents.claim_id = claims.id
WHERE
    claims.id = :claim_id
    AND documents.execution_arn IS NOT NULL
    AND (
        documents.task_token IS NOT NULL
        OR (
            claims.state = 'extracting'
            AND claims.current_proof_of_loss_id = documents.id
        )
    )
ORDER BY documents.id;

-- name: delete_claim_opened_before
-- Documents, fields and decisions go with it: their foreign keys cascade.
DELETE FROM claims
WHERE id = :id AND assignee_sub = :assignee_sub AND opened_at < :moment
RETURNING id;
