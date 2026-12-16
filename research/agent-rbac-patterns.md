# AWS-native RBAC for RAG and text-to-SQL agents

Research for [#5](https://github.com/hslev/aws-learning-journey/issues/5) (child of map #1). Researched 2026-12-16 against AWS docs, AWS pricing pages, the AIP-C01 exam guide and first-party AWS blogs. Prices are us-east-1 list prices as of that date.

**Question:** What AWS-native patterns enforce per-user authorization in a GenAI app, so that an agent refuses or filters data the user isn't entitled to? Which of them are AIP-C01-relevant, and which fit the $30/month budget?

## TL;DR

- **A single pattern isn't enough.** Every first-party reference architecture stacks layers: identity claims (Cognito), then a gate on the entry point and on each tool, then data-level enforcement, then a guardrail on the output. AWS's own guidance says that wherever possible, authorization belongs in **infrastructure or the data service, not in agent code**. The agent is "an orchestrator, not a gatekeeper" ([AWS Security Blog: propagate user authorization context][sec-prop]).
- **RAG side:** Bedrock KB metadata filtering is the standard mechanism. AWS calls it *application-layer* enforcement: "The `bedrock:Retrieve` API doesn't expose metadata filter content as an IAM condition key" ([sec-prop]). Build the filter on the server from verified claims, optionally with a Cedar decision from Verified Permissions ([AWS Architecture Blog: multi-tenant RAG with Verified Permissions][avp-rag]). Cost is close to zero.
- **SQL side:** the strongest budget-fitting pattern is **Athena + Lake Formation data cell filters (row/column security), with queries running under user-scoped IAM credentials**. You get those credentials by exchanging the Cognito ID token through a Cognito **Identity Pool** (rule-based role mapping) or through STS `AssumeRoleWithWebIdentity` with session tags ([AWS Big Data Blog: multi-tenant analytics with AgentCore + Lake Formation][bd-mt]). Lake Formation permissions cost nothing. Athena costs $5/TB with a 10 MB minimum per query, so cents per month at capstone scale.
- **Bedrock KB structured-data (NL-to-SQL) is a poor fit:** it runs **only on Amazon Redshift**, it queries as the **KB service role** (no per-user identity), its table/column exclusions are "not a substitute for guardrails", and **Redshift is explicitly out of scope for AIP-C01**. Redshift Serverless starts at 4 RPU × $0.375 = $1.50/hour with a 60-second minimum charge.
- **Tool-level gate:** **AgentCore Gateway + Policy (Cedar)** evaluates every tool call against JWT-derived principal tags. It is default-deny and forbid-wins, priced at $0.000025 per authorization. It doesn't filter rows, it decides which tools a role may call and with which arguments. AgentCore is in scope for the exam. Verified Permissions is not on the in-scope list.
- **Recommendation:** Cognito groups + custom claims → AgentCore Runtime inbound JWT authorizer → AgentCore Gateway + Policy for tool RBAC → (a) KB `Retrieve` with a server-built metadata filter for documents, (b) Athena under Identity-Pool-mapped role credentials with Lake Formation cell filters for claims data → Bedrock Guardrails on the output, plus a deterministic "refusal" response when the data layer returns nothing or denies access. Estimated RBAC-specific cost: **under $2/month** at capstone traffic.

## 1. Identity flow building blocks (Cognito → agent → data)

| Step | Mechanism | Notes | Source |
|---|---|---|---|
| Claims in the token | Cognito user pool groups (`cognito:groups` is in **both** ID and access tokens) and `custom:` attributes (ID token only by default) | | [Cognito pre-token trigger][cog-pretoken] |
| Enrich the access token | Pre token generation trigger **V2_0** adds or overrides claims in the access token. Requires the **Essentials** or **Plus** feature plan. Essentials includes 10,000 MAU free, and Identity Pools are free. | V1 (Lite) can only customize the ID token, plus groups in the access token | [cog-pretoken], [Cognito pricing][cog-price] |
| STS session tags | Add a `https://aws.amazon.com/tags` claim (`principal_tags`, `transitive_tag_keys`) to the ID token. STS reads it during `AssumeRoleWithWebIdentity`, so IAM policies can use `${aws:PrincipalTag/department}` | Requires Cognito registered as an IAM OIDC provider, and `sts:TagSession` in the trust policy | [sec-prop] |
| Entry authN/Z | AgentCore Runtime/Gateway **inbound JWT authorizer**: discovery URL, allowed audiences/clients/scopes, plus **required custom claims** (`EQUALS`, `CONTAINS`, `CONTAINS_ANY`, e.g. "Group must equal Developer") | Rejects the request before agent code runs | [AgentCore inbound JWT][ac-jwt] |
| Token reaches agent code | Runtime drops custom headers by default. Allow-list `X-Id-Token` with `requestHeaderAllowlist`. Gateway forwards it to Lambda targets through the target's `metadataConfiguration.allowedRequestHeaders` | | [sec-prop], [bd-mt] |
| User-scoped AWS creds | **(a)** Cognito Identity Pool `GetId` + `GetCredentialsForIdentity`, with a rule-based mapping from claim to IAM role, or **(b)** STS `AssumeRoleWithWebIdentity` with session tags (one shared role, ABAC) | The Lambda that does the exchange holds **no data permissions** ("a credential broker, not a data accessor") | [bd-mt], [sec-prop] |
| Workforce alternative | IAM Identity Center + Trusted Identity Propagation to Lake Formation/Athena | Built for workforce SAML/SCIM identities. AWS recommends Cognito for external users | [bd-mt], [AWS Security Blog: identity-aware data agents with TIP][sec-tip] |

**Rule that every source repeats:** derive identity only from the **validated token** on the server. Never accept it from the LLM's tool arguments or from the client body ([sec-prop], [avp-rag]).

## 2. Pattern-by-pattern

### 2.1 Bedrock Knowledge Base metadata filtering (RAG, pre-retrieval filter)

- **How it works:** each document gets a `<file>.metadata.json` sidecar in S3 (e.g. `{"metadataAttributes": {"department": "dept-a"}}`). At query time, `Retrieve`/`RetrieveAndGenerate` receive `retrievalConfiguration.vectorSearchConfiguration.filter` with operators `equals`, `notEquals`, `in`, `notIn`, numeric comparisons, `listContains`, `stringContains`, `startsWith`, combined through `andAll`/`orAll` with up to 5 per group and one level of nesting ([KB query config][kb-cfg]).
- **Vector store caveats:** S3 Vectors doesn't support `startsWith` or `stringContains`. `in`, `notIn` and `listContains` are "best supported" on OpenSearch Serverless and Neptune. On S3 Vectors, the safe choice is an `orAll` of `equals` clauses ([kb-cfg]).
- **Trap: do not use implicit metadata filtering for authorization.** In that mode the *model* generates the filter from the user's query ([kb-cfg]), so it is controlled by the prompt.
- **Where enforcement happens:** the filter is applied *before* similarity search, so the FM never sees unauthorized chunks ([avp-rag]). But it is **logical, not IAM, isolation**. If the middleware fails open, data leaks. For a hard boundary AWS recommends one KB per tenant with IAM resource policies ([avp-rag], [sec-prop]).
- **Ingestion hardening** ([avp-rag]):
  - Skip documents that have no sidecar, so nothing is indexed untagged.
  - Allow only the tagging Lambda to write the bucket.
  - Gate `s3:PutObject` on `aws:PrincipalTag/department`.
  - Use S3 versioning plus CloudTrail alarms to detect sidecar tampering.
- **Cost floor:** no extra charge for filtering. It costs the same as the KB and vector store you'd run anyway.
- **Exam:** Bedrock Knowledge Bases is in scope. Skill 1.4.2 covers metadata frameworks ("custom attributes", "tagging systems"). Skill 2.3.3 covers "role-based access control for model and data access" ([D1][exam-d1], [D2][exam-d2]). **High relevance.**

### 2.2 Amazon Verified Permissions (Cedar policy engine, app-level PDP)

- **How it works:** the reference architecture has two independent layers ([avp-rag]):
  1. An API Gateway Lambda authorizer validates the Cognito JWT, then calls `IsAuthorized` for each `cognito:groups` value: may this user call the API at all?
  2. Middleware calls Verified Permissions for each KB resource and turns the permitted departments into an `equals`/`orAll` metadata filter. If nothing is permitted it returns an empty result: **deny-by-default, fail-closed**.

  Policies such as `permit(principal in UserGroup::"dept-c", action == Action::"query", resource);` can change at runtime without a redeploy.
- **Caveats:** the API Gateway authorizer cache TTL (default 300 s) delays revocation, so use 0–60 s where revocation matters. Lock down `verifiedpermissions:CreatePolicy`/`UpdatePolicy`/`DeletePolicy` ([avp-rag]).
- **Cost floor:** $0.000005 per `IsAuthorized` call, no minimum fee. Batch calls cost $0.00015 each ([AVP pricing][avp-price]). At 10k calls/month that's about $0.05.
- **Exam:** **not on the AIP-C01 in-scope service list** ([in-scope][exam-in]). The underlying idea, RBAC for data access in skill 2.3.3, is examinable. **Low–medium relevance.** It's a good portfolio talking point but overlaps with AgentCore Policy, which *is* in scope through AgentCore.

### 2.3 AgentCore Identity and AgentCore Policy (agent/tool boundary)

- **AgentCore Identity:**
  - inbound JWT validation for Runtime and Gateway, including required-claim rules ([ac-jwt])
  - an automatic **workload identity** for each agent
  - a token vault and outbound OAuth, including on-behalf-of token exchange (RFC 8693) to SaaS APIs ([AgentCore Identity][ac-id], [sec-prop])

  It costs nothing extra when used through Runtime or Gateway ([AgentCore pricing][ac-price]).
- **AgentCore Policy:** a policy engine attached to a **Gateway**. It "intercepts all agent traffic through Amazon Bedrock AgentCore Gateways and evaluates each request … before allowing tool access" ([AgentCore Policy][ac-pol]).
  - Policies are written in Cedar, or in Dogwood, a Cedar superset that adds temporal and session conditions and Guardrails signals. They can also be authored from natural language, with automated-reasoning checks for policies that are over-permissive or never satisfiable.
  - The principal is `AgentCore::OAuthUser` (from the JWT `sub`), with **tags holding JWT claims**, e.g. `principal.getTag("cognito:groups")` ([core concepts][ac-pol-cc]). Default-deny and forbid-wins. A **`LOG_ONLY`** mode lets you test policies before switching to `ENFORCE` ([interceptors blog][ml-int]).
  - **Gateway interceptors** (Lambda functions before and after each tool call) can inject user ID, geography or tenant credentials *before* policy evaluation, and can filter or redact responses ([ml-int]).
- **Where enforcement happens:** at the tool call. This is **tool-level RBAC and argument checks, not row filtering**. AWS's worked example is an *insurance claims* lakehouse agent with three roles: policyholder, adjuster, admin.
  - Cedar forbids `get_claims_summary` for policyholders.
  - An interceptor plus policy blocks EU users from individual claim records.
  - Lake Formation does the row and column security underneath ([ml-int]).
- **Cost floor:**
  - Policy: $0.000025 per authorization request.
  - Gateway: $0.005 per 1,000 invocations.
  - Runtime: consumption-billed per second (arm: $0.1276/vCPU-h, $0.0169/GB-h).
  - NL policy authoring: $0.13 per 1,000 input tokens. The pricing page is internally inconsistent on the unit, so confirm before relying on it.

  No free tier is listed for Runtime or Gateway ([ac-price]).
- **Exam:** Amazon Bedrock AgentCore is **in scope** ([exam-in]). Skill 2.1.3 covers "IAM policies to enforce resource boundaries", skill 2.1.7 covers MCP servers, and skill 2.3.3 covers identity federation and RBAC ([exam-d2]). **High relevance.**

### 2.4 Cognito groups/claims propagation

Covered in §1. On its own it is the *input* to every other layer, not an enforcement point. The exception is the inbound JWT authorizer's required-claim rules, which act as a coarse gate on who may call this agent. Cognito is **in scope** ([exam-in]). **High relevance.** Budget: $0 under 10k MAU on Essentials, and Identity Pools are free ([cog-price]).

### 2.5 Lake Formation row/column/cell security and IAM data-layer enforcement (text-to-SQL, DB-level)

- **How it works:**
  - LF-Tags provide tag-based access control (TBAC) on databases and tables.
  - **Data cell filters** add a row filter expression plus column include/exclude, e.g. `RowFilter: team = 'Team A'`.
  - Grants go to the IAM roles that the user's credentials resolve to.
  - Athena then returns only permitted cells **even if the LLM wrote `SELECT *` without a WHERE clause**: "even if an agent constructs a broad SQL query, the results are automatically scoped to what the caller's IAM role is permitted to see" ([bd-mt], [ml-int]).
- **Athena caveats** ([Athena + LF considerations][ath-lf]):
  - Cell filters **don't apply to views**.
  - The Athena query-results S3 location isn't protected by Lake Formation, and neither is query history. Use a separate workgroup and results prefix for each role.
  - Some table-property metadata can leak column names.
- **Same principle on other stores:**
  - DynamoDB: an IAM condition `dynamodb:LeadingKeys = ${aws:PrincipalTag/department}` with session-tagged credentials. "The IAM policy blocks the API call itself" ([sec-prop]).
  - Aurora PostgreSQL: native PostgreSQL row-level security policies keyed on a session variable. That is standard PostgreSQL, not an AWS feature. It wasn't researched in depth here.
  - Redshift: has RLS too, but see §2.6.
- **Cost floor:**
  - Lake Formation permissions: "provided at no charge" ([LF pricing][lf-price]).
  - Athena: $5/TB scanned with a **10 MB minimum per query** ([Athena pricing][ath-price]), so 1,000 tiny queries ≈ 10 GB ≈ $0.05.
  - Plus S3 storage and Glue Data Catalog.
  - For a relational store, Aurora Serverless v2 can **auto-pause at 0 ACU**: no instance charge while paused, about 15 s to resume, longer after 24 h idle ([Aurora auto-pause][aur-pause]).
- **Exam:** skill 3.2.1 names "AWS Lake Formation to provide granular data access" and "IAM policies to enforce secure data access patterns" ([D3][exam-d3]). Athena, AWS Glue and Aurora are in scope ([exam-in]). Lake Formation itself is **not** on the in-scope list, even though a skill statement names it. **High relevance.**

### 2.6 Bedrock Knowledge Bases with a structured data store (managed NL-to-SQL)

- **How it works:**
  - **Amazon Redshift is the only query engine** (Serverless or Provisioned). Data lives in Redshift or in the Glue Data Catalog, governed by Lake Formation.
  - Supports `Retrieve`, `RetrieveAndGenerate`, and `GenerateQuery` (NL → SQL only) ([KB structured][kb-sql], [prereqs][kb-sql-pre]).
  - The KB connects as its **service role**, IAM user `IAMR:<role>`. For Glue/Lake Formation data, you grant Lake Formation Describe/Select **to the service role** ([kb-sql-pre]). **No per-end-user identity reaches the database**, so per-user RLS doesn't come for free.
- **Security notes in the docs** ([kb-sql-pre], [kb-sql-create]):
  - "Executing arbitrary SQL queries can be a security risk … use restricted roles, read-only databases, and sandboxing."
  - Never grant CREATE, UPDATE or DELETE.
  - Inclusions and exclusions "aren't a substitute for guardrails and [are] only intended for improving model accuracy".
- **Per-user workaround:** call **`GenerateQuery`** to get the SQL only, then execute it yourself under user-scoped credentials on the governed engine. The engine is still Redshift, though.
- **Cost floor:** Redshift Serverless minimum 4 RPU × $0.375/RPU-h = **$1.50/h** with a 60-second minimum charge, and new users get a one-time $300 credit that expires after 90 days ([Redshift pricing][rs-price]). A few active hours a day already breaks $30/month.
- **Exam:** **Amazon Redshift is explicitly listed as out of scope for AIP-C01** ([out-of-scope][exam-out]). "Text-to-SQL transformations to ensure deterministic results" appears in skill 3.1.2 as a *safety* technique ([exam-d3]), but not tied to this feature. **Low relevance, and over budget. Skip.**

### 2.7 Semantic-layer approaches

- AWS has no standalone "semantic layer" service in this space. The closest native artefacts:
  - **KB structured-data generation context:** table and column descriptions, include/exclude, curated NL→SQL examples. This is "non-deterministic and … only intended for improving model accuracy" ([kb-sql-create]), so it is an accuracy aid, not a control.
  - **Amazon Quick Sight** topics and Q. Quick Sight is in scope ([exam-in]), but it is a BI product with its own per-user licensing. Not evaluated against the budget here.
- **Pattern that does enforce:** a **semantic layer of governed tools**. The agent picks curated metrics and dimensions, or emits SQL that a tool validates against a read-only allow-list, and the tool **injects the caller's identity server-side** before executing on Athena under scoped credentials, with byte-scan limits. Examples:
  - AWS's data-mesh agent: `run_query` "validates SQL against a read-only allowlist, injects customer identity for row-level filtering, and executes through Athena with byte-scan cost limits"; `get_user_tables` lists only tables Lake Formation lets the user see ([ML Blog: agentic data mesh][ml-mesh]).
  - The interceptors blog exposes `query_claims`, `get_claim_details` and `get_claims_summary` as role-gated tools next to a raw `text_to_sql` tool ([ml-int]).
- **Where enforcement happens:** a *SQL rewrite or injection* layer in application code. It is defense in depth on top of Lake Formation, never a replacement. The same blog notes that vector-store metadata ACLs "can't express role hierarchies, attribute-based access, and row-level filters", which is why the structured side should rely on the data layer ([ml-mesh]).
- **Exam:** indirect, through skills 3.1.2/3.1.4 (deterministic text-to-SQL, Lambda post-processing validation) and 1.5.6 (MCP and function-calling access) ([exam-d3], [exam-d1]).

### 2.8 Post-generation guardrail (output layer)

Bedrock Guardrails runs after retrieval, through `RetrieveAndGenerate.generationConfiguration.guardrailConfiguration` or `ApplyGuardrail` ([kb-cfg]):

- contextual grounding: is the response grounded in retrieved context?
- PII redaction
- denied topics, e.g. "other adjusters' claims"

The Verified Permissions reference flow ends with this step ([avp-rag]). AgentCore Policy can also condition on Guardrails scores within a policy ([ac-pol-cc]).

It is **not an authorization control**, because it can't know entitlements. It catches leakage and handles refusals. **Cost:** content filters and denied topics are $0.15 per 1,000 text units each. I found the $0.15 rate through search rather than reading the [Bedrock pricing][br-price] page myself, so confirm it there. **Exam:** central to D3 (skills 3.1.1–3.1.4, 3.2.2, 3.2.3). **High relevance.**

## 3. Comparison

| Pattern | Enforcement point | Deterministic? | Per-user identity reaches data? | Cost floor (idle) | AIP-C01 relevance | Budget fit |
|---|---|---|---|---|---|---|
| Cognito groups/claims + pre-token V2 | Token (input to everything) | yes | via the layers below | $0 (<10k MAU) | High | Yes |
| AgentCore Runtime inbound JWT claim rules | Entry | yes | n/a | $0 idle | High | Yes |
| AgentCore Gateway + Policy (Cedar) | Tool call | yes | principal = JWT `sub` + claim tags | $0 idle; $0.000025/authz | High | Yes |
| Verified Permissions | App PDP (API authorizer / middleware) | yes | app passes groups | $0 idle; $0.000005/call | Low–Med (not in scope list) | Yes |
| KB metadata filter | Pre-retrieval | yes, *if built server-side* | no (logical filter) | $0 extra | High | Yes |
| KB implicit filter | Pre-retrieval, model-generated | **no** | no | $0 extra | Med | Never for authZ |
| Lake Formation cell filters via Athena + scoped creds | DB/engine | yes | **yes** | $0 idle; 10 MB/query min | High (skill 3.2.1) | Yes |
| IAM ABAC (session tags) on DynamoDB/S3 | AWS API | yes | **yes** | $0 | High | Yes |
| KB structured data (Redshift NL→SQL) | KB service role | no per-user | **no** | $1.50/h when active | Low (Redshift out of scope) | **No** |
| Semantic layer / governed SQL tools | App (SQL rewrite/injection) | yes (code) | as injected | $0 | Med | Yes |
| Bedrock Guardrails | Post-generation | probabilistic filters | n/a | $0 idle; per text unit | High | Yes |

## 4. Recommended layered design for the claims capstone

```
Browser ──(Cognito Essentials: groups adjuster|supervisor|auditor, custom:region; pre-token V2)──►
  AgentCore Runtime  [L1: inbound JWT authorizer, required claim cognito:groups CONTAINS_ANY]
    │  allow-listed X-Id-Token header
    ▼
  Strands agent ──► AgentCore Gateway
                    [L2: request interceptor injects user_id/region from the validated token;
                         AgentCore Policy (Cedar) = tool-level RBAC, default-deny, LOG_ONLY → ENFORCE]
                      ├─ search_documents (Lambda) → KB Retrieve with filter built from verified claims
                      │                              [L3a: metadata pre-filter, fail-closed when no groups]
                      └─ query_claims / text_to_sql (Lambda credential broker → Identity Pool role)
                                                     → Athena (engine v3, per-role workgroup)
                                                     [L3b: Lake Formation data cell filters = row/col security]
  Response ──► [L4: Bedrock Guardrails: grounding, PII redaction, denied topics]
           ──► [L5: "refuse" contract: AccessDenied or empty-by-policy → explicit refusal message, logged]
```

- **L3b is the guarantee. Everything above it is defense in depth.** Write the evals so that a prompt-injected `SELECT * FROM claims` from an adjuster returns only their region's rows. That shows the data layer holds even when the agent is compromised.
- **Distinguish two kinds of "nothing":** "no data exists" and "you're not entitled to it". Use `get_user_tables` (Lake Formation-filtered catalog listing, [ml-mesh]) or a Cedar deny from the Gateway to tell them apart, so the agent can *refuse* instead of hallucinating. Policy decisions and Lake Formation/CloudTrail logs supply the audit trail that skills 3.3.2 and 3.3.4 ask for.
- **Pick one Cedar engine.** AgentCore Policy is in scope and sits at the tool boundary. Add Verified Permissions only if you also want an API Gateway front door, and accept that it is off-syllabus.
- **Avoid:** Redshift (budget, and out of exam scope); OpenSearch Serverless as the vector store (standing capacity cost, not verified here); KB implicit filtering for authorization.

**Estimated RBAC-specific spend** at about 2,000 agent turns/month with about 3 tool calls each. Base KB, vector store and LLM costs are excluded.

| Item | Estimate |
|---|---|
| Cognito | $0 |
| Lake Formation | $0 |
| Identity Pool | $0 |
| AgentCore Policy | 6,000 × $0.000025 ≈ $0.15 |
| Gateway | ≈ $0.03 |
| Athena | ≤ 6,000 × 10 MB ≈ 60 GB ≈ $0.30 |
| Guardrails | low single dollars |
| **Total** | **under $2/month** |

## 5. Open points / not verified

- **Bedrock Guardrails rates:** the current sensitive-information-filter rate wasn't confirmed on the live pricing page. Content filters and denied topics are $0.15 per 1,000 text units, but that comes from search results rather than a fetch of [br-price].
- **AgentCore Policy NL-authoring price:** its unit is ambiguous on the pricing page (per 1,000 vs per 1 M tokens). It only matters if you author policies in natural language.
- **Aurora PostgreSQL native RLS:** an option if the claims store ends up relational instead of S3/Iceberg. It wasn't researched against AWS docs. Per-user identity would have to be passed as a session variable by the tool, which is application-trusted rather than IAM-enforced.
- **Exam service lists:** the AIP-C01 in-scope and out-of-scope lists are "non-exhaustive and subject to change" ([exam-in]).

## Sources

- [sec-prop]: AWS Security Blog, "Propagate user authorization context in AI agents with Amazon Bedrock AgentCore" (2026-08-19): https://aws.amazon.com/blogs/security/propagate-user-authorization-context-in-ai-agents-with-amazon-bedrock-agentcore/
- [avp-rag]: AWS Architecture Blog, "Secure multi-tenant RAG with Amazon Bedrock and Verified Permissions" (2026-06-22): https://aws.amazon.com/blogs/architecture/secure-multi-tenant-rag-with-amazon-bedrock-and-verified-permissions/
- [bd-mt]: AWS Big Data Blog, "Deliver multi-tenant AI analytics at scale with AgentCore and Lake Formation" (2026-11-05): https://aws.amazon.com/blogs/big-data/deliver-multi-tenant-ai-analytics-at-scale-with-agentcore-and-lake-formation/
- [ml-int]: AWS ML Blog, "Secure AI agents with Policy and Lambda interceptors in Amazon Bedrock AgentCore gateway" (2026-06-01): https://aws.amazon.com/blogs/machine-learning/secure-ai-agents-with-policy-and-lambda-interceptors-in-amazon-bedrock-agentcore-gateway/
- [ml-mesh]: AWS ML Blog, "Building agentic AI applications with a modern data mesh strategy on AWS": https://aws.amazon.com/blogs/machine-learning/building-agentic-ai-applications-with-a-modern-data-mesh-strategy-on-aws/
- [sec-tip]: AWS Security Blog, "Identity-aware AI data agents with AWS Lake Formation and Trusted Identity Propagation": https://aws.amazon.com/blogs/security/identity-aware-ai-data-agents-with-aws-lake-formation-and-trusted-identity-propagation/
- [kb-cfg]: Bedrock User Guide, "Configure and customize queries and response generation": https://docs.aws.amazon.com/bedrock/latest/userguide/kb-test-config.html
- [kb-sql]: Bedrock User Guide, "Build a knowledge base by connecting to a structured data store": https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-build-structured.html
- [kb-sql-pre]: Bedrock User Guide, "Set up your query engine and permissions …": https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-prereq-structured.html
- [kb-sql-create]: Bedrock User Guide, "Create a knowledge base by connecting to a structured data store": https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-structured-create.html
- [ac-pol]: AgentCore Dev Guide, "Policy in Amazon Bedrock AgentCore": https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/policy.html
- [ac-pol-cc]: AgentCore Dev Guide, "Core concepts" (Policy): https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/policy-core-concepts.html
- [ac-id]: AgentCore Dev Guide, "AgentCore Identity": https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/identity.html
- [ac-jwt]: AgentCore Dev Guide, "Configure inbound JWT authorizer": https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/inbound-jwt-authorizer.html
- [ac-price]: AgentCore pricing: https://aws.amazon.com/bedrock/agentcore/pricing/
- [avp-price]: Verified Permissions pricing: https://aws.amazon.com/verified-permissions/pricing/
- [cog-pretoken]: Cognito Dev Guide, "Pre token generation Lambda trigger": https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-lambda-pre-token-generation.html
- [cog-price]: Cognito pricing: https://aws.amazon.com/cognito/pricing/
- [ath-lf]: Athena User Guide, "Considerations and limitations for querying data registered with Lake Formation": https://docs.aws.amazon.com/athena/latest/ug/lf-athena-limitations.html
- [ath-price]: Athena pricing: https://aws.amazon.com/athena/pricing/
- [lf-price]: Lake Formation pricing: https://aws.amazon.com/lake-formation/pricing/
- [rs-price]: Redshift pricing: https://aws.amazon.com/redshift/pricing/
- [aur-pause]: Aurora User Guide, "Scaling to Zero ACUs with automatic pause and resume": https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2-auto-pause.html
- [br-price]: Bedrock pricing: https://aws.amazon.com/bedrock/pricing/
- [exam-d1]: AIP-C01 Domain 1: https://docs.aws.amazon.com/aws-certification/latest/ai-professional-01/ai-professional-01-domain1.html
- [exam-d2]: AIP-C01 Domain 2: https://docs.aws.amazon.com/aws-certification/latest/ai-professional-01/ai-professional-01-domain2.html
- [exam-d3]: AIP-C01 Domain 3: https://docs.aws.amazon.com/aws-certification/latest/ai-professional-01/ai-professional-01-domain3.html
- [exam-in]: AIP-C01 in-scope services: https://docs.aws.amazon.com/aws-certification/latest/ai-professional-01/aip-01-in-scope-services.html
- [exam-out]: AIP-C01 out-of-scope services: https://docs.aws.amazon.com/aws-certification/latest/ai-professional-01/aip-01-out-of-scope-services.html

[sec-prop]: https://aws.amazon.com/blogs/security/propagate-user-authorization-context-in-ai-agents-with-amazon-bedrock-agentcore/
[avp-rag]: https://aws.amazon.com/blogs/architecture/secure-multi-tenant-rag-with-amazon-bedrock-and-verified-permissions/
[bd-mt]: https://aws.amazon.com/blogs/big-data/deliver-multi-tenant-ai-analytics-at-scale-with-agentcore-and-lake-formation/
[ml-int]: https://aws.amazon.com/blogs/machine-learning/secure-ai-agents-with-policy-and-lambda-interceptors-in-amazon-bedrock-agentcore-gateway/
[ml-mesh]: https://aws.amazon.com/blogs/machine-learning/building-agentic-ai-applications-with-a-modern-data-mesh-strategy-on-aws/
[sec-tip]: https://aws.amazon.com/blogs/security/identity-aware-ai-data-agents-with-aws-lake-formation-and-trusted-identity-propagation/
[kb-cfg]: https://docs.aws.amazon.com/bedrock/latest/userguide/kb-test-config.html
[kb-sql]: https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-build-structured.html
[kb-sql-pre]: https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-prereq-structured.html
[kb-sql-create]: https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-structured-create.html
[ac-pol]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/policy.html
[ac-pol-cc]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/policy-core-concepts.html
[ac-id]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/identity.html
[ac-jwt]: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/inbound-jwt-authorizer.html
[ac-price]: https://aws.amazon.com/bedrock/agentcore/pricing/
[avp-price]: https://aws.amazon.com/verified-permissions/pricing/
[cog-pretoken]: https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-lambda-pre-token-generation.html
[cog-price]: https://aws.amazon.com/cognito/pricing/
[ath-lf]: https://docs.aws.amazon.com/athena/latest/ug/lf-athena-limitations.html
[ath-price]: https://aws.amazon.com/athena/pricing/
[lf-price]: https://aws.amazon.com/lake-formation/pricing/
[rs-price]: https://aws.amazon.com/redshift/pricing/
[aur-pause]: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2-auto-pause.html
[br-price]: https://aws.amazon.com/bedrock/pricing/
[exam-d1]: https://docs.aws.amazon.com/aws-certification/latest/ai-professional-01/ai-professional-01-domain1.html
[exam-d2]: https://docs.aws.amazon.com/aws-certification/latest/ai-professional-01/ai-professional-01-domain2.html
[exam-d3]: https://docs.aws.amazon.com/aws-certification/latest/ai-professional-01/ai-professional-01-domain3.html
[exam-in]: https://docs.aws.amazon.com/aws-certification/latest/ai-professional-01/aip-01-in-scope-services.html
[exam-out]: https://docs.aws.amazon.com/aws-certification/latest/ai-professional-01/aip-01-out-of-scope-services.html
