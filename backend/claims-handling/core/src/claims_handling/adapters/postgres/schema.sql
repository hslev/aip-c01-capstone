-- The Claims Handling schema, as it should be. Change it here, then run
-- `mise run //backend/claims-handling/core:migration <name>` to have Atlas write
-- the migration. Never edit a migration by hand.
--
-- Every moment is a timestamptz from the application's clock, never now().
-- Every state-like column is text with a CHECK, never an ENUM: widening a CHECK
-- is an ordinary migration.

-- Which migrations this database has. The migration runner owns the rows.
CREATE TABLE schema_migrations (
    version text PRIMARY KEY,
    checksum text NOT NULL,
    applied_at timestamptz NOT NULL
);

-- Claims Handling's view of an Adjuster, copied from their ID token. Cognito
-- stays the authority on identity and role; this table never grants access.
CREATE TABLE adjusters (
    sub text PRIMARY KEY,
    display_name text NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);

-- The last Claim Number given in each UTC year. A row lock, not a sequence,
-- because a sequence leaves a gap when its transaction rolls back.
CREATE TABLE claim_number_counters (
    year integer PRIMARY KEY,
    last_value integer NOT NULL,
    CONSTRAINT claim_number_counters_last_value_check
    CHECK (last_value BETWEEN 1 AND 999999)
);

CREATE TABLE claims (
    id uuid PRIMARY KEY,
    claim_number text NOT NULL,
    state text NOT NULL,
    opened_via text NOT NULL,
    -- A hash of who opened it and their Idempotency-Key. Unique, so a request that
    -- arrives again opens nothing, whatever else was forgotten about it.
    opening_key text NOT NULL,
    assignee_sub text NOT NULL,
    current_proof_of_loss_id uuid,
    -- What a Likely Duplicate is found by: entered values, else extracted ones.
    policy_number text,
    date_of_loss date,
    likely_duplicate_of uuid,
    duplicate_acknowledged_at timestamptz,
    opened_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    reviewed_at timestamptz,
    CONSTRAINT claims_claim_number_key UNIQUE (claim_number),
    CONSTRAINT claims_opening_key_key UNIQUE (opening_key),
    CONSTRAINT claims_state_check CHECK (
        state IN ('opened', 'extracting', 'awaiting_review', 'reviewed')
    ),
    CONSTRAINT claims_opened_via_check CHECK (opened_via IN ('form', 'upload')),
    CONSTRAINT claims_assignee_sub_fkey
    FOREIGN KEY (assignee_sub) REFERENCES adjusters (sub),
    CONSTRAINT claims_likely_duplicate_of_fkey
    FOREIGN KEY (likely_duplicate_of) REFERENCES claims (id) ON DELETE SET NULL
);

-- My Claims: one Adjuster's Claims, newest first (UUIDv7 ids sort by time).
CREATE INDEX claims_assignee_sub_id_idx ON claims (assignee_sub, id DESC);
CREATE INDEX claims_policy_number_date_of_loss_idx
ON claims (policy_number, date_of_loss);

-- One row per upload grant; superseded rows are kept.
CREATE TABLE proof_of_loss_documents (
    id uuid PRIMARY KEY,
    claim_id uuid NOT NULL,
    status text NOT NULL,
    s3_key text NOT NULL,
    s3_version_id text,
    s3_etag text,
    execution_arn text,
    -- Set while the pipeline waits for the Review; NULL once it is used.
    task_token text,
    extraction_failure text,
    redacted_key text,
    pii_entity_counts jsonb,
    redaction_failed boolean NOT NULL DEFAULT FALSE,
    granted_at timestamptz NOT NULL,
    received_at timestamptz,
    -- When the extraction ended, well or not; the Review is waited for since then.
    extracted_at timestamptz,
    superseded_at timestamptz,
    CONSTRAINT proof_of_loss_documents_status_check
    CHECK (status IN ('granted', 'received', 'superseded')),
    CONSTRAINT proof_of_loss_documents_claim_id_fkey
    FOREIGN KEY (claim_id) REFERENCES claims (id) ON DELETE CASCADE
);

CREATE INDEX proof_of_loss_documents_claim_id_idx
ON proof_of_loss_documents (claim_id);

ALTER TABLE claims ADD CONSTRAINT claims_current_proof_of_loss_id_fkey
FOREIGN KEY (current_proof_of_loss_id) REFERENCES proof_of_loss_documents (id);

-- One row per field value: read from a Proof of Loss, or entered in the form.
CREATE TABLE field_values (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    claim_id uuid NOT NULL,
    origin text NOT NULL,
    proof_of_loss_id uuid,
    field_key text NOT NULL,
    raw text,
    -- Canonical text: an ISO date, a 2-place decimal, an enum code, true/false.
    normalised text,
    confidence numeric(4, 3),
    boxes jsonb,
    CONSTRAINT field_values_origin_check
    CHECK (origin IN ('extraction', 'form')),
    CONSTRAINT field_values_proof_of_loss_id_check
    CHECK ((origin = 'extraction') = (proof_of_loss_id IS NOT NULL)),
    CONSTRAINT field_values_claim_id_fkey
    FOREIGN KEY (claim_id) REFERENCES claims (id) ON DELETE CASCADE,
    CONSTRAINT field_values_proof_of_loss_id_fkey
    FOREIGN KEY (proof_of_loss_id) REFERENCES proof_of_loss_documents (id)
    ON DELETE CASCADE
);

CREATE UNIQUE INDEX field_values_extraction_key
ON field_values (proof_of_loss_id, field_key) WHERE origin = 'extraction';
CREATE UNIQUE INDEX field_values_form_key
ON field_values (claim_id, field_key) WHERE origin = 'form';

-- The Adjuster's word on each field; the value here is the final one.
CREATE TABLE review_decisions (
    claim_id uuid NOT NULL,
    field_key text NOT NULL,
    decision text NOT NULL,
    value text,
    value_origin text NOT NULL,
    decided_at timestamptz NOT NULL,
    PRIMARY KEY (claim_id, field_key),
    CONSTRAINT review_decisions_decision_check
    CHECK (decision IN ('accept', 'correct')),
    CONSTRAINT review_decisions_value_origin_check
    CHECK (value_origin IN ('extraction', 'form', 'adjuster')),
    CONSTRAINT review_decisions_claim_id_fkey
    FOREIGN KEY (claim_id) REFERENCES claims (id) ON DELETE CASCADE
);

-- What the flood damaged, and the facts the Review left out, as the Adjuster last
-- saved them. Documents, because they are only read whole (Claims Handling ADR 0002);
-- the application checks what is in them.
CREATE TABLE settlement_sheets (
    claim_id uuid PRIMARY KEY,
    -- Counts the changes, so that a change based on an older sheet is refused.
    revision integer NOT NULL,
    items jsonb NOT NULL,
    facts jsonb NOT NULL,
    changed_at timestamptz NOT NULL,
    CONSTRAINT settlement_sheets_revision_check CHECK (revision >= 1),
    CONSTRAINT settlement_sheets_claim_id_fkey
    FOREIGN KEY (claim_id) REFERENCES claims (id) ON DELETE CASCADE
);
