-- Create "adjusters" table
CREATE TABLE "adjusters" ("sub" text NOT NULL, "display_name" text NOT NULL, "created_at" timestamptz NOT NULL, "updated_at" timestamptz NOT NULL, PRIMARY KEY ("sub"));
-- Create "claim_number_counters" table
CREATE TABLE "claim_number_counters" ("year" integer NOT NULL, "last_value" integer NOT NULL, PRIMARY KEY ("year"), CONSTRAINT "claim_number_counters_last_value_check" CHECK ((last_value >= 1) AND (last_value <= 999999)));
-- Create "claims" table
CREATE TABLE "claims" ("id" uuid NOT NULL, "claim_number" text NOT NULL, "state" text NOT NULL, "opened_via" text NOT NULL, "assignee_sub" text NOT NULL, "current_proof_of_loss_id" uuid NULL, "policy_number" text NULL, "date_of_loss" date NULL, "likely_duplicate_of" uuid NULL, "duplicate_acknowledged_at" timestamptz NULL, "opened_at" timestamptz NOT NULL, "updated_at" timestamptz NOT NULL, "reviewed_at" timestamptz NULL, PRIMARY KEY ("id"), CONSTRAINT "claims_claim_number_key" UNIQUE ("claim_number"), CONSTRAINT "claims_likely_duplicate_of_fkey" FOREIGN KEY ("likely_duplicate_of") REFERENCES "claims" ("id") ON UPDATE NO ACTION ON DELETE SET NULL, CONSTRAINT "claims_opened_via_check" CHECK (opened_via = ANY (ARRAY['form'::text, 'upload'::text])), CONSTRAINT "claims_state_check" CHECK (state = ANY (ARRAY['opened'::text, 'extracting'::text, 'awaiting_review'::text, 'reviewed'::text])));
-- Create index "claims_assignee_sub_id_idx" to table: "claims"
CREATE INDEX "claims_assignee_sub_id_idx" ON "claims" ("assignee_sub", "id" DESC);
-- Create index "claims_policy_number_date_of_loss_idx" to table: "claims"
CREATE INDEX "claims_policy_number_date_of_loss_idx" ON "claims" ("policy_number", "date_of_loss");
-- Create "field_values" table
CREATE TABLE "field_values" ("id" bigint NOT NULL GENERATED ALWAYS AS IDENTITY, "claim_id" uuid NOT NULL, "origin" text NOT NULL, "proof_of_loss_id" uuid NULL, "field_key" text NOT NULL, "raw" text NULL, "normalised" text NULL, "confidence" numeric(4,3) NULL, "boxes" jsonb NULL, PRIMARY KEY ("id"), CONSTRAINT "field_values_origin_check" CHECK (origin = ANY (ARRAY['extraction'::text, 'form'::text])), CONSTRAINT "field_values_proof_of_loss_id_check" CHECK ((origin = 'extraction'::text) = (proof_of_loss_id IS NOT NULL)));
-- Create index "field_values_extraction_key" to table: "field_values"
CREATE UNIQUE INDEX "field_values_extraction_key" ON "field_values" ("proof_of_loss_id", "field_key") WHERE (origin = 'extraction'::text);
-- Create index "field_values_form_key" to table: "field_values"
CREATE UNIQUE INDEX "field_values_form_key" ON "field_values" ("claim_id", "field_key") WHERE (origin = 'form'::text);
-- Create "proof_of_loss_documents" table
CREATE TABLE "proof_of_loss_documents" ("id" uuid NOT NULL, "claim_id" uuid NOT NULL, "status" text NOT NULL, "s3_key" text NOT NULL, "s3_version_id" text NULL, "s3_etag" text NULL, "execution_arn" text NULL, "task_token" text NULL, "extraction_failure" text NULL, "redacted_key" text NULL, "pii_entity_counts" jsonb NULL, "redaction_failed" boolean NOT NULL DEFAULT false, "granted_at" timestamptz NOT NULL, "received_at" timestamptz NULL, "extracted_at" timestamptz NULL, "superseded_at" timestamptz NULL, PRIMARY KEY ("id"), CONSTRAINT "proof_of_loss_documents_status_check" CHECK (status = ANY (ARRAY['granted'::text, 'received'::text, 'superseded'::text])));
-- Create index "proof_of_loss_documents_claim_id_idx" to table: "proof_of_loss_documents"
CREATE INDEX "proof_of_loss_documents_claim_id_idx" ON "proof_of_loss_documents" ("claim_id");
-- Create "review_decisions" table
CREATE TABLE "review_decisions" ("claim_id" uuid NOT NULL, "field_key" text NOT NULL, "decision" text NOT NULL, "value" text NULL, "value_origin" text NOT NULL, "decided_at" timestamptz NOT NULL, PRIMARY KEY ("claim_id", "field_key"), CONSTRAINT "review_decisions_decision_check" CHECK (decision = ANY (ARRAY['accept'::text, 'correct'::text])), CONSTRAINT "review_decisions_value_origin_check" CHECK (value_origin = ANY (ARRAY['extraction'::text, 'form'::text, 'adjuster'::text])));
-- Create "schema_migrations" table
CREATE TABLE "schema_migrations" ("version" text NOT NULL, "checksum" text NOT NULL, "applied_at" timestamptz NOT NULL, PRIMARY KEY ("version"));
-- Modify "claims" table
ALTER TABLE "claims" ADD CONSTRAINT "claims_assignee_sub_fkey" FOREIGN KEY ("assignee_sub") REFERENCES "adjusters" ("sub") ON UPDATE NO ACTION ON DELETE NO ACTION, ADD CONSTRAINT "claims_current_proof_of_loss_id_fkey" FOREIGN KEY ("current_proof_of_loss_id") REFERENCES "proof_of_loss_documents" ("id") ON UPDATE NO ACTION ON DELETE NO ACTION;
-- Modify "field_values" table
ALTER TABLE "field_values" ADD CONSTRAINT "field_values_claim_id_fkey" FOREIGN KEY ("claim_id") REFERENCES "claims" ("id") ON UPDATE NO ACTION ON DELETE CASCADE, ADD CONSTRAINT "field_values_proof_of_loss_id_fkey" FOREIGN KEY ("proof_of_loss_id") REFERENCES "proof_of_loss_documents" ("id") ON UPDATE NO ACTION ON DELETE CASCADE;
-- Modify "proof_of_loss_documents" table
ALTER TABLE "proof_of_loss_documents" ADD CONSTRAINT "proof_of_loss_documents_claim_id_fkey" FOREIGN KEY ("claim_id") REFERENCES "claims" ("id") ON UPDATE NO ACTION ON DELETE CASCADE;
-- Modify "review_decisions" table
ALTER TABLE "review_decisions" ADD CONSTRAINT "review_decisions_claim_id_fkey" FOREIGN KEY ("claim_id") REFERENCES "claims" ("id") ON UPDATE NO ACTION ON DELETE CASCADE;
