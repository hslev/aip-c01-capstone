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
