-- name: lock_claim_state
SELECT state FROM claims
WHERE id = :claim_id
FOR UPDATE;

-- name: find_settlement_sheet
SELECT
    revision,
    items,
    facts,
    changed_at
FROM settlement_sheets
WHERE claim_id = :claim_id;

-- name: store_settlement_sheet
INSERT INTO settlement_sheets (claim_id, revision, items, facts, changed_at)
VALUES (:claim_id, :revision, :items, :facts, :at)
ON CONFLICT (claim_id) DO UPDATE
    SET
        revision = excluded.revision,
        items = excluded.items,
        facts = excluded.facts,
        changed_at = excluded.changed_at;
