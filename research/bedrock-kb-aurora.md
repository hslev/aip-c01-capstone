# A Bedrock Knowledge Base on an auto-pausing Aurora

Research for issue 150, 2026-12-29. Region us-east-1. Read from documentation only: nothing was created or called in the AWS account.

Labels used below:

- **Undocumented**: AWS says nothing about it. Only a trial can answer.
- **Field report**: seen in someone's public code or notes, not in AWS documentation.
- **Inference**: our conclusion from documented facts and this repo's code. Not tested.

## Short answer

- **It fits our cluster.** Bedrock needs pgvector, the Data API, one table with fixed columns, three indexes and a database login in Secrets Manager. It connects through the Data API, so ADR 0005's "no VPC" holds.
- **Our migration runner can create the table; the login is the awkward part.** Atlas Community does not manage extensions or roles, and a password must not be in a migration file.
- **For exact clause ids, use one clause per chunk.** Pre-split files with chunking `NONE` and a metadata file each do this. Hierarchical chunking does not label chunks with a clause id.
- **Hybrid search and Cohere Rerank 3.5 are available.** Retrieve returns text, source location, metadata and a score. It does not return a clause id unless we supply one.
- **A paused cluster makes Retrieve fail; it does not just make it slow.** AWS does not document the error. Field reports show a `ValidationException` whose message contains `resuming after being auto-paused`. The SDK does not retry it, so we must warm up or retry ourselves, for 30 seconds or more.
- **The Knowledge Base has no standing charge.** The real cost is Aurora awake time. OpenTofu covers everything except starting an ingestion job.
- **Floci has no Knowledge Base support**, so only the table and migrations can be tested below the `cloud` tier.

## 1. What it requires

### Cluster

| Requirement | Source | Our cluster |
| --- | --- | --- |
| pgvector 0.5.0 or later | [Aurora as a Knowledge Base][vectordb] | Aurora PostgreSQL 17 ships 0.8.0 (17.4 to 17.7) up to 0.8.6 (17.12) ([extension versions][ext]) |
| RDS Data API enabled | [Aurora as a Knowledge Base][vectordb] | Yes, `enable_http_endpoint = true` |
| Login stored in Secrets Manager | [Aurora as a Knowledge Base][vectordb] | Only the RDS-managed master secret exists |
| Cluster in the same AWS account as the Knowledge Base | [Knowledge Base setup][setup] | Yes |

We pin only `engine_version = "17"`, so the exact pgvector version depends on the minor version that is running. Extensions do not upgrade themselves when the engine does ([extension versions][ext]).

### Schema, role and table

This is AWS's own setup ([Aurora as a Knowledge Base][vectordb]). The schema, table and column names are free to choose.

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA bedrock_integration;
CREATE ROLE bedrock_user WITH PASSWORD '...' LOGIN;
GRANT ALL ON SCHEMA bedrock_integration TO bedrock_user;

-- created while logged in as bedrock_user
CREATE TABLE bedrock_integration.bedrock_kb (
  id uuid PRIMARY KEY,
  embedding vector(1024),
  chunks text,
  metadata json,
  custom_metadata jsonb
);
```

- The first four columns are required. The vector size must match the embedding model.
- `custom_metadata` is optional but recommended. Without it, the table needs one column per metadata attribute before ingestion ([sync][sync]).
- The field mapping cannot be changed after the Knowledge Base is created ([setup][setup]).

### Indexes

From [Aurora as a Knowledge Base][vectordb] and [setup][setup]:

| Index | Status |
| --- | --- |
| HNSW on `embedding` with `vector_cosine_ops` | Required. `ef_construction = 256` is recommended from pgvector 0.6.0 |
| GIN on `to_tsvector('simple', chunks)` | Required. `'english'` is suggested for better hybrid search on English text |
| GIN on `custom_metadata` | Required if the column exists |

pgvector applies filters after the vector scan, so a filtered query can return too few rows. AWS recommends setting `hnsw.iterative_scan = 'relaxed_order'` and `hnsw.max_scan_tuples = 20000` on the database, from pgvector 0.8.0 ([Aurora as a Knowledge Base][vectordb]).

### Permissions

The Knowledge Base service role needs ([service role][perm]):

- `rds:DescribeDBClusters`, `rds-data:ExecuteStatement` and `rds-data:BatchExecuteStatement` on the cluster;
- `secretsmanager:GetSecretValue` on the login secret;
- `bedrock:InvokeModel` on the embedding model;
- read access to the S3 source. Scope this to the policy text prefix, because anyone who can start ingestion can index whatever the role can read.

### Can our migrations create it?

| Object | Through our runner? |
| --- | --- |
| Extension, schema, table, indexes, grants, `ALTER DATABASE ... SET` | Yes (inference). All are allowed inside the single transaction the runner opens per file. `CREATE INDEX CONCURRENTLY` is not, but an empty table does not need it |
| Role with a password | The SQL would run, but the password would sit in git. It has to be set another way |

Three points about Atlas:

- Atlas lists extensions and roles as Pro features ([Atlas features][atlas]). We pin Community 1.4.0. Expect a hand-written migration, signed with `atlas migrate hash`, for the extension and grants.
- Our dev database URL has `search_path=public`, which limits Atlas to one schema ([dev database][atlasdev]). A separate `bedrock_integration` schema would be outside its view.
- **Not checked**: whether Community rejects or ignores `CREATE EXTENSION` in `schema.sql`, and whether our drift gate accepts the hand-written migration. Both can be tried offline.

Options for the login:

| Option | For | Against |
| --- | --- | --- |
| Reuse the RDS master secret | No new secret, no password handling | Gives the Knowledge Base full rights over Claims Handling data. AWS's setup uses a separate user |
| Separate `bedrock_user` and secret | Least privilege | $0.40 a month, a step that sets the password outside migrations, and a change to ADR 0005, which keeps only one secret |

## 2. Chunking and metadata

### Chunking options for clause ids

From [chunking][chunk] and [custom transformation][custom]:

| Option | Behaviour | Clause id on each result? |
| --- | --- | --- |
| Default or fixed size | About 300 tokens, or a size we set | No. A chunk can cross clauses |
| Hierarchical | Matches small child chunks, returns the larger parent. Can return fewer results than asked | No. Boundaries follow token counts, not clauses |
| Semantic | Splits by meaning, at extra model cost | No |
| `NONE`, one file per clause | Each file is one chunk | **Yes**, from its metadata file or file name |
| `NONE` plus a Lambda | Our code splits, and can attach metadata per chunk | **Yes**, but adds a Lambda and an intermediate bucket |
| CSV, one row per clause | Each row's columns become metadata, as strings ([CSV metadata][csv]) | **Yes**, if the content field fits in one chunk |
| Direct ingestion | We send text, attributes and our own document id, up to 25 documents per call ([direct ingestion][direct]) | **Yes** |

- For a short text that we control, one file per clause with `NONE` is the option with the fewest moving parts (inference).
- `NONE` loses the parent context that hierarchical chunking gives. A clause that only makes sense under its heading needs that heading in its text, or in metadata that is embedded.
- The chunking strategy cannot be changed after the data source is created ([S3 connector][s3]).
- With parsed content such as Markdown, a chunk next to a table or figure can be replaced by the whole page or table text. `NONE` is not affected ([chunking][chunk]).

### Metadata files

From the [S3 connector][s3] page:

- The file is `<name>.<ext>.metadata.json`, next to its source, at most 10 KB.
- Values are strings, numbers, booleans or lists of strings.
- `includeForEmbedding: true` also adds the attribute to the text that is embedded.
- Editing only the metadata file can skip re-embedding, unless the source is a CSV or a Lambda is used ([sync][sync]).

### Filters

From [query configuration][query]:

- Operators include `equals`, `notEquals`, numeric comparisons, `in`, `notIn`, `stringContains`, `listContains`, `andAll` and `orAll`.
- `startsWith` works only on OpenSearch Serverless.
- `in`, `notIn`, `stringContains` and `listContains` are described as "best supported" on OpenSearch Serverless. How they behave on Aurora is **undocumented**.
- Safe choice on Aurora: `equals`, with `orAll` for several values. A group takes up to 5 filters and can be nested one level.

## 3. Hybrid search, reranking and citations

### Hybrid search

- Aurora has supported it since [April 2025][hybrid], and the [query configuration][query] page agrees.
- The [API reference][vsc] still says only OpenSearch Serverless supports it. We treat that as out of date, but it needs a cloud check.
- If the store cannot do hybrid, the query falls back to semantic search. If the type is not set, Bedrock chooses. So set `HYBRID` explicitly.
- **Undocumented**: how the two result lists are merged, and the scale of the score. Do not hard-code a score threshold.

### Cohere Rerank 3.5

- It is `cohere.rerank-v3-5:0`, the only reranker offered in us-east-1 ([supported models][rrsup]).
- It runs inside the Retrieve call through `rerankingConfiguration`, returning 1 to 100 results ([API reference][rrcfg]).
- The **Knowledge Base service role** needs `bedrock:Rerank` and `bedrock:InvokeModel`. The model also needs AWS Marketplace subscription permissions ([prerequisites][rrpre]).
- No Aurora-specific limits are documented.

### What Retrieve returns

Each result has these fields ([result][result]):

| Field | Content |
| --- | --- |
| `content` | The chunk text |
| `location` | The S3 URI, or our document id for direct ingestion |
| `metadata` | Our attributes plus Bedrock's `x-amz-bedrock-kb-*` keys |
| `score` | Relevance |

There are no character offsets. Ready-made `citations` come only from RetrieveAndGenerate. With Retrieve, our agent must cite the clause id from `metadata`, and our code should check that each cited id was among the results.

## 4. Pausing and resuming

### What Aurora does

From the [auto-pause guide][pause]:

- A Data API request to a paused cluster starts the resume, even though that request fails.
- Resuming takes about 15 seconds, or 30 seconds or more after a pause longer than 24 hours.
- AWS advises retrying, with timeouts longer than that.
- The Data API returns `DatabaseResumingException` ([reference][dre]). It is an HTTP 400 and the SDKs do not retry it ([maintainer reply][sdk]).

### What Bedrock does

**Undocumented.** [Retrieve's error list][retrieve] does not mention a paused store. Field reports agree with each other:

- **Retrieve** fails with `ValidationException`. One set of notes quotes it: "The vector database encountered an error while processing the request: The Aurora DB instance ... is resuming after being auto-paused. Please wait a few seconds and try again. (Service: RdsData, Status Code: 400 ...)" ([notes][fr1]). A [sample app][fr2] matches the same type and message.
- **StartIngestionJob** can fail with the same message ([example][fr3]). [Another script][fr4] says it can also be a misleading `ResourceNotFoundException` or an "invalid storage configuration" error.

`ValidationException` is also what a malformed request returns, so retry code must match the message, not only the type.

| Question | Status |
| --- | --- |
| Does Bedrock retry internally first? | Undocumented. The field reports suggest not for long enough |
| What if the cluster pauses during an ingestion job? | Undocumented. Unlikely while it is writing (inference) |
| Does creating the Knowledge Base work on a paused cluster? | Undocumented. Warm up first |
| How do we recover from a failed job? | Check `failureReasons` ([job][job]), then run it again. Syncing is incremental ([sync][sync]) |

### Retry or warm up

No AWS guidance covers Bedrock specifically. From the facts above (inference):

1. Before Retrieve, StartIngestionJob or creating the Knowledge Base, run `SELECT 1` until it succeeds. `wait_until_awake` in `capstone_platform/data_api.py` already does this.
2. Also retry Retrieve when the message contains `resuming after being auto-paused`, because the cluster can pause between the two calls.
3. Allow at least 30 seconds, and preferably 60. API Gateway stops waiting at 29 seconds, so this cannot sit inside a synchronous request.

### Does the Knowledge Base keep the cluster awake?

- **Undocumented**, but probably not when idle. Bedrock reaches Aurora through the Data API and has no documented background polling (inference).
- Each Retrieve or sync does restart the 5-minute idle timer. The guide warns that frequent Data API requests prevent pausing ([auto-pause guide][pause]).
- To check: leave an idle Knowledge Base attached and confirm that `ServerlessDatabaseCapacity` returns to 0.

## 5. Cost, OpenTofu and testing

### Cost

| Item | Price | Source |
| --- | --- | --- |
| Knowledge Base with our own store | No Bedrock query charge | [AWS blog][migblog] |
| Titan Text Embeddings V2 | $0.02 per million tokens | [Price list][plbr] |
| Cohere Rerank 3.5 | $2.00 per 1,000 queries of up to 100 chunks | [Bedrock pricing][brprice] |
| Aurora Serverless v2 | $0.12 per ACU-hour | [Aurora pricing][auprice] |
| Aurora storage and I/O | $0.10 per GB-month, $0.20 per million I/Os | [Aurora pricing][auprice] |
| Data API | $0.35 per million requests | [Aurora pricing][auprice], from an example that does not name its region |
| Second secret, if chosen | $0.40 a month | [Price list][plsm] |

Embedding a short policy text costs well under a cent. Awake time dominates: one isolated query keeps the cluster up for at least 5 minutes, which is $0.005 at 0.5 ACU and $0.02 at our 2 ACU maximum.

### OpenTofu

| Need | Resource |
| --- | --- |
| Knowledge Base | [`aws_bedrockagent_knowledge_base`][tfkb], storage type `RDS`, including `custom_metadata_field` |
| Data source | [`aws_bedrockagent_data_source`][tfds] |
| Role, bucket, files, optional secret | The usual `aws_iam_*`, `aws_s3_*` and `aws_secretsmanager_*` resources |
| Start ingestion | **None** in provider 6.75.0, as a resource or an [action][tfact]. It needs a Lambda or script that calls StartIngestionJob |

- The order is: migration, Knowledge Base, data source, ingestion.
- Changing the storage or embedding settings replaces the Knowledge Base, and changing chunking replaces the data source.
- Only one ingestion job can run at a time per Knowledge Base, and StartIngestionJob is limited to one call every 10 seconds ([quotas][quota]).

### Which tier can test what

Floci documents `bedrock`, `bedrock-runtime` and `bedrock-agentcore`, but not the two Knowledge Base APIs, `bedrock-agent` and `bedrock-agent-runtime` ([services][floci]).

| Tier | Can test |
| --- | --- |
| Offline | Clause splitting, metadata files, retry logic against a faked error, the OpenTofu plan |
| `integration` | The migration, table and indexes. Local pgvector is 1.0.0 and Aurora's is 0.8.x, so a pass does not prove Aurora behaves the same |
| `cloud` only | Knowledge Base creation, ingestion, Retrieve, hybrid search, filters, reranking and its permissions, the resume error, idle pausing, retrieval quality |

## Left for later tickets

1. **Database login**: reuse the master secret, or add `bedrock_user` with its own secret and amend ADR 0005. If separate, decide what sets the password.
2. **Table location**: the `public` schema, which Atlas can see, or a separate schema that it cannot.
3. **Chunking**: aws-learning-journey#7 chose hierarchical, which does not give clause ids. Keep it, or move to one clause per chunk.
4. **Ingestion trigger**: what starts the job after a deploy or a text change.
5. **Warm-up**: where it happens, and what the Adjuster sees during a 15 to 30 second wait.
6. **Cloud checks**: the exact resume errors, idle pausing, hybrid search on Aurora, and filters other than `equals`.

Two facts that touch the wider plan:

- **AgentCore Gateway's built-in Knowledge Base target accepts only Managed Knowledge Bases** ([Gateway target][gw]). A Knowledge Base on Aurora needs a Lambda target. That Lambda is also a natural place for warm-up, retry and clause ids.
- **AWS now recommends its Managed Knowledge Base**, available since [June 2026][managed]. It uses AWS's own storage, not Aurora, at $5 per GB-month and $1 per 1,000 Retrieve calls ([Bedrock pricing][brprice]).

## Not verified

- Nothing here was run, including the SQL.
- The Bedrock resume errors come from field reports, not from AWS.
- Atlas Community's handling of `CREATE EXTENSION` was not tried.

[vectordb]: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/AuroraPostgreSQL.VectorDB.html
[ext]: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraPostgreSQLReleaseNotes/AuroraPostgreSQL.Extensions.html
[setup]: https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-setup.html
[perm]: https://docs.aws.amazon.com/bedrock/latest/userguide/kb-permissions.html
[atlas]: https://atlasgo.io/features
[atlasdev]: https://atlasgo.io/concepts/dev-database
[chunk]: https://docs.aws.amazon.com/bedrock/latest/userguide/kb-chunking.html
[custom]: https://docs.aws.amazon.com/bedrock/latest/userguide/kb-custom-transformation.html
[csv]: https://docs.aws.amazon.com/bedrock/latest/userguide/kb-metadata.html
[direct]: https://docs.aws.amazon.com/bedrock/latest/userguide/kb-direct-ingestion-add.html
[s3]: https://docs.aws.amazon.com/bedrock/latest/userguide/s3-data-source-connector.html
[sync]: https://docs.aws.amazon.com/bedrock/latest/userguide/kb-data-source-sync-ingest.html
[query]: https://docs.aws.amazon.com/bedrock/latest/userguide/kb-test-config.html
[hybrid]: https://aws.amazon.com/about-aws/whats-new/2025/04/amazon-bedrock-knowledge-bases-hybrid-search-aurora-postgresql-mongo-db-atlas-vector-stores/
[vsc]: https://docs.aws.amazon.com/bedrock/latest/APIReference/API_agent-runtime_KnowledgeBaseVectorSearchConfiguration.html
[rrsup]: https://docs.aws.amazon.com/bedrock/latest/userguide/rerank-supported.html
[rrcfg]: https://docs.aws.amazon.com/bedrock/latest/APIReference/API_agent-runtime_VectorSearchBedrockRerankingConfiguration.html
[rrpre]: https://docs.aws.amazon.com/bedrock/latest/userguide/rerank-prereq.html
[result]: https://docs.aws.amazon.com/bedrock/latest/APIReference/API_agent-runtime_KnowledgeBaseRetrievalResult.html
[retrieve]: https://docs.aws.amazon.com/bedrock/latest/APIReference/API_agent-runtime_Retrieve.html
[pause]: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2-auto-pause.html
[dre]: https://docs.aws.amazon.com/sdkfornet/v4/apidocs/items/RDSDataService/TDatabaseResumingException.html
[sdk]: https://github.com/aws/aws-sdk-js-v3/issues/6701
[fr1]: https://github.com/nutslove/Knowledges/blob/f1824792cd26c36dfbf187298a3ed71d16ea0099/AWS/Bedrock%E3%81%AB%E3%81%A4%E3%81%84%E3%81%A6.md
[fr2]: https://github.com/AnggaPradiktas/chainlit-langchain-bedrock-sample/blob/512dc01522d6f5b7a8ede1beac2559e0a9bb8699/chainlit_app.py
[fr3]: https://github.com/lets-getitnow/customai/blob/HEAD/amplify/functions/utils/BedrockDatasourceCreator.ts
[fr4]: https://github.com/DemirhanCelik/Breaking-Barrier-2026-AWS/blob/HEAD/infra/scripts/resync-codeorg-unit6.mjs
[job]: https://docs.aws.amazon.com/bedrock/latest/APIReference/API_agent_IngestionJob.html
[migblog]: https://aws.amazon.com/blogs/machine-learning/migrate-to-amazon-bedrock-managed-knowledge-base-with-your-coding-agent/
[plbr]: https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrock/current/us-east-1/index.json
[plsm]: https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSSecretsManager/current/us-east-1/index.json
[brprice]: https://aws.amazon.com/bedrock/pricing/
[auprice]: https://aws.amazon.com/rds/aurora/pricing/
[tfkb]: https://github.com/hashicorp/terraform-provider-aws/blob/v6.75.0/website/docs/r/bedrockagent_knowledge_base.html.markdown
[tfds]: https://github.com/hashicorp/terraform-provider-aws/blob/v6.75.0/website/docs/r/bedrockagent_data_source.html.markdown
[tfact]: https://github.com/hashicorp/terraform-provider-aws/tree/v6.75.0/website/docs/actions
[quota]: https://aws.amazon.com/blogs/machine-learning/build-and-deploy-an-automatic-sync-solution-for-amazon-bedrock-knowledge-bases/
[floci]: https://floci.io/floci/services/
[gw]: https://docs.aws.amazon.com/bedrock/latest/userguide/kb-gateway-target.html
[managed]: https://aws.amazon.com/about-aws/whats-new/2026/06/amazon-bedrock-managed-knowledge-base/
