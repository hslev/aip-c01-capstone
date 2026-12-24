-- Modify "claims" table
ALTER TABLE "claims" ADD COLUMN "opening_key" text NOT NULL, ADD CONSTRAINT "claims_opening_key_key" UNIQUE ("opening_key");
