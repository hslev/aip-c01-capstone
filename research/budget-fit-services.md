# Serverless services that fit a $30/month scale-to-zero budget

Research for [#3](https://github.com/hslev/aws-learning-journey/issues/3) (child of map [#1](https://github.com/hslev/aws-learning-journey/issues/1)).
Researched 2026-12-16 against official AWS pricing pages and docs. Prices are **us-east-1 on-demand** unless noted. Where a pricing page only shows the rate inside a worked example, that is noted. Re-check the live pages before you rely on a number.

## TL;DR

- **Everything the capstone needs has a pay-per-use option with no idle floor.** The budget killers are a few always-on resources, and you can design around all of them:
  - **OpenSearch Serverless Classic:** at least 2 OCUs always on. At $0.24/OCU-hr that is about $350/month, or about $175/month in dev mode at 1 OCU.
  - **NAT Gateway:** $0.045/hr, about $33/month.
  - **App Runner:** keeps one instance warm, about $2.5–10/month, and is closed to new customers.
  - **Redshift Serverless:** this is the only engine Bedrock structured-data Knowledge Bases supports. It has no idle cost, but every query is billed at a 4 RPU × 60 s minimum.
- **Two things have changed for new accounts in 2026 (exam-relevant):**
  - **Bedrock Agents ("Classic")** stopped taking new customers on 2026-07-30. Accounts with no prior usage get `AccessDeniedException` on `CreateAgent`. The successor is AgentCore (harness or code-defined agents).
  - **App Runner** closed to new customers on 2026-04-30. The successor is ECS Express Mode.
  - Comprehend PII detection is **not** affected. Only topic modeling, event detection and prompt-safety are closed.
- **OpenSearch Serverless now has a "NextGen" generation that scales to zero**, so the "OpenSearch = $350/month floor" rule of thumb no longer holds. It still costs about 2 OCUs × $0.24/hr while awake, plus a 10-minute idle tail every time it wakes. **S3 Vectors stays the cheapest vector store** for this workload.
- **Cheapest combination:** S3 Vectors + DynamoDB/S3+Athena (or Aurora Serverless v2 with min 0 ACU) + BDA standard output or Textract DetectDocumentText plus an LLM + AgentCore Runtime/Gateway/Memory + Step Functions Standard + Cognito Essentials + Guardrails + CloudWatch/X-Ray within the free tier.
  - **Light dev workload estimate: about $10–15/month**, or about $15–22 with Aurora and Redshift Serverless added. The detailed estimate is at the end.

## Hidden fixed floors to avoid (cross-cutting)

| Item | Floor | Source | How to avoid |
|---|---|---|---|
| NAT Gateway | $0.045/hr (about $33/month) + $0.045/GB | [VPC pricing](https://aws.amazon.com/vpc/pricing/) | Don't put Lambda or agents in a VPC. Reach Aurora through the RDS Data API. |
| Public IPv4 | $0.005/hr per address (about $3.65/month), in use or idle | [VPC pricing](https://aws.amazon.com/vpc/pricing/) | Fargate tasks with public IPs pay this, so prefer Lambda or AgentCore. |
| KMS customer-managed key | $1/month per key (+$1 per rotation, first two only) | [KMS pricing](https://aws.amazon.com/kms/pricing/) | Use AWS-managed keys, which are free to store. |
| Secrets Manager | $0.40/secret/month | [Secrets Manager pricing](https://aws.amazon.com/secrets-manager/pricing/) | Needed for Aurora with Bedrock KB. Small, but it is fixed. |
| Lambda Provisioned Concurrency / SnapStart cache | Time-based charges | [Lambda pricing](https://aws.amazon.com/lambda/pricing/) | Don't enable them. |

---

## 1. Vector store

| Option | Idle floor | Per-use | Gotchas | Verdict |
|---|---|---|---|---|
| **S3 Vectors** | **$0** (vector buckets are free; S3 has "no minimum charge") | Storage $0.06/GB-mo; PUT $0.20/GB (**128 KB minimum per PUT**); queries $2.50/M; query data processed $0.004/TB for the first 100K vectors; data returned $0.01/GB after 500 KB/query free | Bedrock KB uses it natively. Float32 only, no binary vectors. With KB, 1 KB custom metadata and 35 keys per vector. Hierarchical chunking can exceed the metadata limit. Best for infrequent queries. Available in **us-east-1 and eu-central-1**. | **Best fit.** Pennies per month. |
| OpenSearch Serverless **NextGen** (collection group, min 0 OCU) | $0 when idle | $0.24/OCU-hr (pricing-page example rate). Wakes as **2 search workers / 1 indexing worker**. Scales to zero only after **10 idle minutes, which you can't configure**. Storage billed separately. | Cold start 10–30 s per component. An *empty* NextGen group keeps its minimum OCU. Available wherever OSS is. I didn't confirm Bedrock KB compatibility with NextGen collections. | **Marginal.** About 40 awake hours × ~3 OCU ≈ $29. You would blow the budget unless you batch your usage. Good exam topic; poor cost fit. |
| OpenSearch Serverless **Classic** | **2 OCU minimum** (1 OCU in dev mode with redundancy off) → about $175–350/month | $0.24/OCU-hr | Vector collections don't share OCUs with search or time-series collections. | **Does not fit.** |
| Aurora PostgreSQL + pgvector (Serverless v2, min 0 ACU) | Storage only ($0.10/GB-mo) + Secrets Manager $0.40 | $0.12/ACU-hr while awake; I/O $0.20/M | Bedrock KB needs an HNSW and GIN index, plus Data API/Secrets Manager. KB queries wake the DB (about 15 s, or 30 s+ after a 24 h pause). | **Fits if you already use Aurora for claims data**: one DB serves both purposes. |
| Bedrock **Managed Knowledge Base** (new, about June 2026) | **$5/GB of raw data/month** (vector store, parsing, embeddings and rerank included) | Retrieve $1/1K calls; Agentic Retrieve $4/1K + $1/1K underlying | Regions include us-east-1 and eu-central-1. Has native ACL filtering, which is interesting for RBAC. | **Fits for a small corpus** (<1 GB ≈ $5). Retrieval at $1/1K costs more than S3 Vectors. |
| Neptune Analytics, Pinecone, Redis, MongoDB Atlas | Provisioned m-NCU, or third-party | — | — | Out of scope. |

Sources: [S3 pricing](https://aws.amazon.com/s3/pricing/) · [S3 Vectors regions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-vectors-regions-quotas.html) · [KB vector store prerequisites](https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-setup.html) · [OpenSearch pricing](https://aws.amazon.com/opensearch-service/pricing/) · [OSS scale to zero](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/serverless-scale-to-zero.html) · [NextGen OSS launch](https://aws.amazon.com/blogs/aws/introducing-the-next-generation-of-amazon-opensearch-serverless-for-building-your-agentic-ai-applications/) · [Bedrock pricing](https://aws.amazon.com/bedrock/pricing/) · [Managed KB launch](https://aws.amazon.com/blogs/aws/introducing-amazon-bedrock-managed-knowledge-base-for-faster-more-accurate-enterprise-ai-applications/) · [Managed KB regions](https://docs.aws.amazon.com/bedrock/latest/userguide/kb-managed-regions.html)

Embeddings: Titan Text Embeddings V2 costs $0.02 per 1M input tokens ([AWS launch blog](https://aws.amazon.com/blogs/machine-learning/get-started-with-amazon-titan-text-embeddings-v2-a-new-state-of-the-art-embeddings-model-on-amazon-bedrock/)), which is negligible.

## 2. Analytics / relational store for claims data

| Option | Idle floor | Per-use | Gotchas | Verdict |
|---|---|---|---|---|
| **Aurora Serverless v2, min 0 ACU (auto-pause)** | **Storage only** ($0.10/GB-mo Standard); "You aren't charged for instance capacity while an instance is in the paused state" | $0.12/ACU-hr (Standard); I/O $0.20/M; 0.5 ACU steps | Needs PG ≥ 16.3/15.7/14.12/13.15. Pause timeout is 5 min–1 day (default 5 min). Resume takes about 15 s, or 30 s+ after 24 h paused. **It won't pause with open connections, RDS Proxy, logical replication, zero-ETL or a global DB.** Maintenance wakes it for at least 20 min. pg_cron jobs are skipped while paused. Avoid a VPC-attached Lambda (NAT cost) by using the Data API. | **Fits.** Real SQL and pgvector in one place; good for text-to-SQL over claims. |
| **Aurora DSQL** | $0 ("usage automatically scales to zero") | $8/M DPU; storage $0.33/GB-mo; **free tier 100K DPU + 1 GB/month** | PostgreSQL-16 compatible, but distributed, with IAM-token auth. I didn't verify pgvector support; check [SQL compatibility](https://docs.aws.amazon.com/aurora-dsql/latest/userguide/working-with-postgresql-compatibility.html). Available in us-east-1 and eu-central-1. | **Fits, and is probably free at dev scale.** Less exam coverage than Aurora. |
| **S3 + Glue Data Catalog + Athena** | $0 (Glue: first 1M objects and 1M requests/month free) | $5/TB scanned, 10 MB minimum per query | Latency of seconds. Capacity reservations (4 DPU minimum) aren't needed. | **Fits**, at about $0.01 for dev queries. |
| **DynamoDB on-demand** | $0 (25 GB storage free) | $0.625/M WRU, $0.125/M RRU; $0.25/GB-mo above 25 GB | The always-free 25 WCU/RCU applies to provisioned mode only. NoSQL is poor for ad-hoc analytics. | **Fits** for operational claim state, not for the query agent. |
| **Redshift Serverless** (needed for **Bedrock KB structured data / text-to-SQL**) | $0 idle ("no compute charges during idle periods") | $0.375/RPU-hr, **4 RPU minimum base, 60 s minimum charge** → about $0.025 minimum per query burst; storage $0.024/GB-mo; $300 trial credit for 90 days | Bedrock structured KB **only** uses Redshift (provisioned or Serverless) as the query engine, over Redshift tables or the Glue Data Catalog (S3). | **Fits only if query bursts stay rare** (300 bursts ≈ $7.50). Alternatively, do text-to-SQL yourself with the LLM against Aurora, DSQL or Athena. |

Sources: [Aurora pricing](https://aws.amazon.com/rds/aurora/pricing/) · [Aurora auto-pause](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2-auto-pause.html) · [DSQL pricing](https://aws.amazon.com/rds/aurora/dsql/pricing/) · [DSQL regions](https://docs.aws.amazon.com/aurora-dsql/latest/userguide/what-is-aurora-dsql.html) · [Athena pricing](https://aws.amazon.com/athena/pricing/) · [Glue pricing](https://aws.amazon.com/glue/pricing/) · [DynamoDB on-demand pricing](https://aws.amazon.com/dynamodb/pricing/on-demand/) · [Redshift pricing](https://aws.amazon.com/redshift/pricing/) · [Structured KB query engine](https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-prereq-structured.html)

## 3. Document extraction and PII

| Option | Idle floor | Per-use | Gotchas | Verdict |
|---|---|---|---|---|
| **Bedrock Data Automation (BDA)** | $0 | Documents: **standard output $0.010/page**; **custom (blueprint) output $0.040/page** for ≤30 fields, +$0.0005/page per extra field; images (custom) $0.005 | **Requires cross-Region inference profiles.** In eu-central-1, requests can route across 6 EU regions. In eu-central-1 since 2025-07-16. Also usable as a KB parser at $0.010/page. | **Fits** for ≤ a few hundred pages/month. Custom blueprints at 600 pages ≈ $24, so keep the corpus small. |
| **Textract** | $0 | DetectDocumentText $0.0015/page; AnalyzeDocument Tables $0.015, Forms $0.05, Queries $0.015, F+T+Q $0.07; AnalyzeExpense $0.01; AnalyzeID $0.025 (US West Oregon rates shown on page) | Free tier is 3 months for new customers (1,000 pages/month Detect; 100/month for Forms/Tables/Queries). | **Fits.** Detect + an LLM for field extraction is the cheapest route (about $1 for 600 pages). |
| **Comprehend PII** (DetectPiiEntities) | $0 | $0.0001/unit (100 chars), **3-unit minimum per request**; ContainsPiiEntities $0.000002/unit | Free tier is 50K units/month for 12 months. PII detection is **not** affected by the 2026 Comprehend feature closures. | **Fits** (about $2 for 200 multi-page docs). |
| **Guardrails sensitive-information filter** (PII alternative) | $0 | $0.10 per 1K text units; regex filters free | One service covers both the PII and safety exam topics. | **Fits**, and is cheaper than Comprehend for this use. |

Sources: [Bedrock pricing](https://aws.amazon.com/bedrock/pricing/) · [BDA cross-Region](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-cris.html) · [Bedrock endpoints](https://docs.aws.amazon.com/general/latest/gr/bedrock.html) · [Textract pricing](https://aws.amazon.com/textract/pricing/) · [Comprehend pricing](https://aws.amazon.com/comprehend/pricing/) · [Comprehend availability change](https://docs.aws.amazon.com/comprehend/latest/dg/comprehend-availability-change.html)

## 4. Agent runtime

| Option | Idle floor | Per-use | Gotchas | Verdict |
|---|---|---|---|---|
| **AgentCore Runtime (microVMs)** | $0 ("no upfront commitments or minimum fees") | arm: $0.1276/vCPU-hr, $0.0169/GB-hr; x86: $0.1505 / $0.0199. **No CPU charge during I/O wait.** Per-second billing, 1 s / 128 MB minimum. Runtime v2 reclaims idle memory after 120 s. | Runtime Instances mode is EC2 plus a fee: avoid it. All AgentCore components are in **us-east-1 and eu-central-1**. New customers get up to $200 Free Tier credits. | **Fits** (about $1/month for light use). |
| **AgentCore Gateway** | $0 | $0.005/1K invocations; Search $0.025/1K; tool indexing $0.02/100 tools/month | Exposes Lambda and APIs as MCP tools, and enforces guardrails and policy. | **Fits** (cents). |
| **AgentCore Memory** | $0 | Short-term $1/GB ingest (12 KB min per event), $0.20/GB retrieve; long-term $0.75/1K records-month, $0.50/1K retrievals | — | **Fits** (cents). |
| **AgentCore Identity** | $0 | **Free through Runtime or Gateway**; otherwise $0.010/1K token requests | Integrates with Cognito as the IdP. | **Fits.** |
| **AgentCore Policy** | $0 | $0.000025/authorization request | Directly relevant to RBAC ("refuse what the user isn't entitled to"). | **Fits.** |
| **Bedrock Agents (Classic)** | $0 (no charge itself) | Model and resources only | **Closed to new customers since 2026-07-30.** Accounts without usage in the past 12 months get a 403 on `CreateAgent`/`InvokeInlineAgent`. Model catalog frozen. | **Not available** to a new learner account. Study it for the exam only. |
| **Lambda** | $0 | 1M requests + 400K GB-s free per month; $0.20/M requests; $0.0000166667/GB-s (x86) | Avoid VPC attachment (NAT floor), Provisioned Concurrency and SnapStart. | **Fits**; effectively free. Good for tools and glue. |
| Fargate / ECS Express Mode | $0 if scaled to 0 tasks | x86 $0.04048/vCPU-hr, $0.004446/GB-hr; arm $0.03238 / $0.00356; 1-minute minimum | Public IPv4 costs $3.65/month per task, and you need a load balancer for HTTP. | Possible, but AgentCore and Lambda are cheaper and more exam-relevant. |
| App Runner | **1 provisioned instance when idle**, $0.007/GB-hr (about $2.5/month at 0.5 GB, about $10 at 2 GB) | $0.064/vCPU-hr active | **Closed to new customers since 2026-04-30** (product page; the API reference says 2026-03-31). | **Not available.** |

Models (for sizing): Nova Micro $0.035/$0.14 per 1M tokens in/out; Nova Lite $0.06/$0.24; Nova Pro $0.80/$3.20 ([AWS blog](https://aws.amazon.com/blogs/machine-learning/effective-cost-optimization-strategies-for-amazon-bedrock/)). Claude Haiku 4.5 $1/$5 ([Anthropic](https://www.anthropic.com/news/claude-haiku-4-5)). Regional (non-global) endpoints for Claude 4.5+ cost about 10% more. Check the live [Bedrock pricing](https://aws.amazon.com/bedrock/pricing/) page, which didn't render these rates for me.

Sources: [AgentCore pricing](https://aws.amazon.com/bedrock/agentcore/pricing/) · [AgentCore regions](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agentcore-regions.html) · [Agents Classic maintenance mode](https://docs.aws.amazon.com/bedrock/latest/userguide/agents-classic-maintenance-mode.html) · [Lambda pricing](https://aws.amazon.com/lambda/pricing/) · [Fargate pricing](https://aws.amazon.com/fargate/pricing/) · [App Runner pricing](https://aws.amazon.com/apprunner/pricing/) · [App Runner product page](https://aws.amazon.com/apprunner/)

## 5. Orchestration: Step Functions

- **Standard:** $0.000025 per state transition, with **4,000 transitions/month free (non-expiring)**. Retries count as transitions. Supports `waitForTaskToken`, which suits human-in-the-loop claim review.
- **Express:** $1.00/M requests + $0.00001667/GB-s.
- No fixed cost. **Verdict: fits**, and is usually $0 at dev scale. Bedrock Flows ($0.035/1K node transitions) is a pay-per-use alternative.

Source: [Step Functions pricing](https://aws.amazon.com/step-functions/pricing/)

## 6. Auth: Cognito

- **Essentials:** 10,000 MAU free, then $0.015/MAU. **Lite:** 10,000 free. **Plus:** no free tier, $0.020/MAU (adds threat protection).
- M2M client-credentials tokens cost **$0.00225 per token request with no free tier**, so cache tokens.
- No fixed charges. SMS/email go through SNS/SES.
- **Verdict: Essentials fits at $0.** Use groups or custom claims for RBAC roles.

Source: [Cognito pricing](https://aws.amazon.com/cognito/pricing/)

## 7. Bedrock Guardrails

- Content filters (text) $0.15/1K text units.
- Denied topics $0.15/1K.
- Sensitive-info (PII) $0.10/1K; regex is free.
- Word filters free.
- Contextual grounding $0.10/1K.
- Automated Reasoning $0.17/1K per policy.
- **Verdict: fits** (under $1/month for hundreds of queries). Apply it selectively, for example skipping grounding checks on every internal tool call.

Source: [Bedrock pricing](https://aws.amazon.com/bedrock/pricing/)

## 8. Evaluations

- **Bedrock evaluations:**
  - Automatic algorithmic scores carry no extra charge.
  - LLM-as-a-judge and RAG evaluation pay judge tokens at on-demand rates.
  - Human evaluation costs $0.21/completed task plus inference.
- **AgentCore Evaluations:** $0.50/1K orchestration tasks + $0.20/$1.00 per 1M in/out tokens for the built-in reasoning model. Failed or retried evaluations are not charged.
- **Verdict: fits.** The cost is judge tokens. Run the suite on demand or nightly over a small golden set (about $1–3/month).

Sources: [Bedrock pricing](https://aws.amazon.com/bedrock/pricing/) · [Bedrock evaluations](https://docs.aws.amazon.com/bedrock/latest/userguide/evaluation.html) · [AgentCore pricing](https://aws.amazon.com/bedrock/agentcore/pricing/)

## 9. Observability

- **CloudWatch free tier:**
  - 5 GB logs (ingest + archive + Insights scan)
  - 10 custom metrics
  - 3 dashboards
  - 10 alarms
  - 1M API requests
- **Paid rates:**
  - Logs ingest $0.50/GB (from examples)
  - Custom metrics $0.30/metric-month
- **X-Ray:** first 100K traces recorded + 1M retrieved free each month; then $5/M recorded.
- **AgentCore Observability:** no AgentCore-specific charge. Telemetry is billed as CloudWatch, through Transaction Search spans: free for 3 months or 1M indexed spans, then $0.35/GB ingest and $0.75/M indexed spans.
- **Verdict: fits at roughly $0–1/month.** Watch for metric-cardinality explosions from custom EMF dimensions (each unique combination is a $0.30 metric).

Source: [CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/)

---

## Rough monthly estimate: light dev workload (us-east-1)

Assumptions: 200 claim documents/month (600 pages), 500 agent/query sessions, about 40 hours of DB-awake time, a weekly eval run of 100 cases, a handful of users, and no VPC.

| Component | Choice | Est. $/month |
|---|---|---|
| Vector store | S3 Vectors (about 10K vectors) | 0.30 |
| Embeddings | Titan V2 (about 1M tokens) | 0.02 |
| Extraction | BDA standard output, 600 pages (or Textract Detect + Nova Lite ≈ $1) | 6.00 |
| PII | Guardrails sensitive-info on extracted text | 0.20 |
| Claims DB | DynamoDB + S3/Athena (≈$0.10), **or** Aurora Serverless v2 0-ACU (+≈$5 at 40 h × 1 ACU + storage + $0.40 secret) | 0.10 (5.50) |
| Text-to-SQL | LLM-generated SQL against Athena/Aurora (Redshift Serverless + structured KB would add about $7.50 for 300 bursts) | 0 (7.50) |
| Agent runtime | AgentCore Runtime + Gateway + Memory + Identity | 1.50 |
| LLM inference | Haiku 4.5 for the agent (2.5M in / 0.25M out) + Nova Lite for extraction | 4.00 |
| Guardrails | Content + denied topics + PII on 500 queries | 0.80 |
| Orchestration | Step Functions Standard (within 4K free) + Lambda (free tier) | 0.00 |
| Auth | Cognito Essentials | 0.00 |
| Evals | LLM-as-judge, about 400 cases/month on Haiku | 2.00 |
| Observability | CloudWatch / X-Ray / Transaction Search within or near the free tier | 0.50 |
| Misc | S3 storage, KMS (AWS-managed keys) | 0.20 |
| **Total** | Leanest combination | **≈ $15** |
| **Total** | With Aurora + Redshift-backed structured KB | **≈ $28** |

The main swing factors, in order:
1. **Extraction pages × blueprint type.** Custom BDA at $0.04/page dominates if you reprocess the corpus repeatedly. Cache outputs and use a small synthetic corpus.
2. **Model choice.** Sonnet-class models cost about 3× Haiku. Nova Lite/Micro cost about 15–30× less.
3. **Anything that stays awake:** an Aurora connection left open in an IDE, NextGen OpenSearch bursts, or a NAT gateway.

Set an **AWS Budgets alert at $20 and $30**.

## Open points / not verified

- Whether Bedrock Knowledge Bases accepts **NextGen** OpenSearch Serverless collections as a vector store.
- Whether Aurora DSQL supports pgvector (check the DSQL SQL-compatibility page).
- Exact current eu-central-1 rates. Most pages show us-east-1/us-east-2 examples; Frankfurt is typically about 10–20% higher.
- The live Bedrock pricing page did not render Nova or Claude per-token tables. Model rates above come from AWS and Anthropic blog posts.
