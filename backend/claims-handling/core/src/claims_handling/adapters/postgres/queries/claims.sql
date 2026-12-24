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

-- name: insert_claim
INSERT INTO
    claims (
        id, claim_number, state, opened_via, opening_key, assignee_sub,
        policy_number, date_of_loss, opened_at, updated_at
    )
VALUES (
    :id, :claim_number, :state, :opened_via, :opening_key, :assignee_sub,
    :policy_number, :date_of_loss, :opened_at, :opened_at
);

-- name: insert_entered_value
INSERT INTO field_values (claim_id, origin, field_key, raw, normalised)
VALUES (:claim_id, 'form', :field_key, :raw, :normalised);

-- name: find_claim_id_by_opening_key
SELECT id FROM claims
WHERE opening_key = :opening_key;

-- name: find_claim
SELECT
    claims.id,
    claims.claim_number,
    claims.state,
    claims.opened_via,
    claims.assignee_sub,
    claims.opened_at,
    claims.current_proof_of_loss_id,
    policyholder.normalised AS policyholder_name
FROM claims
LEFT JOIN field_values AS policyholder
    ON
        claims.current_proof_of_loss_id = policyholder.proof_of_loss_id
        AND policyholder.field_key = 'policyholder_name'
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
    policyholder.normalised AS policyholder_name
FROM claims
LEFT JOIN field_values AS policyholder
    ON
        claims.current_proof_of_loss_id = policyholder.proof_of_loss_id
        AND policyholder.field_key = 'policyholder_name'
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
-- Returns the fields it stored; none when the upload no longer counts or was
-- recorded before.
WITH claim AS (
    UPDATE claims
    SET
        state = 'awaiting_review',
        policy_number = coalesce(policy_number, :policy_number),
        date_of_loss = coalesce(date_of_loss, :date_of_loss),
        updated_at = :at
    WHERE
        id = :claim_id
        AND current_proof_of_loss_id = :upload_id
        AND state = 'extracting'
    RETURNING id, current_proof_of_loss_id
),

document AS (
    UPDATE proof_of_loss_documents
    SET extracted_at = :at
    FROM claim
    WHERE proof_of_loss_documents.id = claim.current_proof_of_loss_id
)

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
RETURNING field_key;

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

-- name: delete_claim_opened_before
-- Documents, fields and decisions go with it: their foreign keys cascade.
DELETE FROM claims
WHERE id = :id AND assignee_sub = :assignee_sub AND opened_at < :moment
RETURNING id;
