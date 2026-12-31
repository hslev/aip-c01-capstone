-- Written by hand: free Atlas doesn't manage extensions, schemas or roles, and Bedrock
-- decides how its table looks. Atlas signs the file but compares only "public".
-- The extension stays in "public": every user's search_path finds its type there.
CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA policy_kb;
CREATE TABLE policy_kb.passages (id uuid PRIMARY KEY, embedding vector(1024), chunks text, metadata json, custom_metadata jsonb);
CREATE INDEX passages_by_meaning ON policy_kb.passages USING hnsw (embedding vector_cosine_ops) WITH (ef_construction = 256);
CREATE INDEX passages_by_words ON policy_kb.passages USING gin (to_tsvector('simple', chunks));
CREATE INDEX passages_by_metadata ON policy_kb.passages USING gin (custom_metadata);
-- The user Bedrock logs in as. It can't until the migrator gives it a password. A role
-- belongs to the whole cluster, so another database of it may have made this one.
DO $$ BEGIN CREATE ROLE policy_kb_user LOGIN; EXCEPTION WHEN duplicate_object THEN NULL; END $$;
GRANT ALL ON SCHEMA policy_kb TO policy_kb_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON policy_kb.passages TO policy_kb_user;
-- A search that filters goes on until it has enough rows, not only through the first 40.
ALTER ROLE policy_kb_user SET hnsw.iterative_scan = 'relaxed_order';
ALTER ROLE policy_kb_user SET hnsw.max_scan_tuples = 20000;
