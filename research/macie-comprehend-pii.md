# Macie and Comprehend PII: cost and fit for a $30 budget

Research for [#95](https://github.com/hslev/aip-c01-capstone/issues/95), a child of map [#91](https://github.com/hslev/aip-c01-capstone/issues/91).
Researched 2026-12-23 against the official AWS pricing pages, the AWS docs and API references, and the `hashicorp/aws` provider source (v6.75.0). Prices are **us-east-1 on-demand**. Check the live pages before you rely on a number.

Assumed workload: tens to low hundreds of Proof of Loss documents a month, each a few pages. Comprehend runs inside the pipeline on the extracted text. Macie runs outside the pipeline, over the single intake bucket.

## TL;DR

- **Comprehend: call `DetectPiiEntities` synchronously, one call per document, and redact in code using the returned offsets.**
  - It costs $0.0001 per 100-character unit, with a 3-unit minimum per request. The free tier is 50K units a month for 12 months.
  - A few-page Proof of Loss is about 10–15K characters, which is 100–150 units, or about **$0.01–0.015 per document**.
  - Monthly cost: 30 docs ≈ $0.45, 100 docs ≈ $1.50, 300 docs ≈ $4.50. All three fit inside the free tier while it lasts.
  - The sync limit is 100 KB of UTF-8 text, about 30+ pages of plain text. Split the text only if a document goes over.
- **`ContainsPiiEntities` is 50× cheaper ($0.000002/unit) but saves nothing here.** It returns only labels, with no offsets. A Proof of Loss always contains PII, so a "check first, then detect" gate would never skip a call.
- **The async `StartPiiEntitiesDetectionJob` is the only Comprehend API that returns redacted text** (`Mode=ONLY_REDACTION`). It needs S3 input and output, an IAM data-access role, takes minutes, and allows 10 active jobs. Leave it out of the hot path. It is worth one demo run for the exam if you want it.
- **Comprehend has no entity type for a policy number or a claim number.** NFIP policy and claim numbers need a regex of your own, in the pipeline and as a Macie custom data identifier. Names, addresses, phone numbers, emails, US bank account and routing numbers, SSNs and dates are all built in.
- **Macie: enable it and keep automated sensitive data discovery (ASDD) on, scoped to the intake bucket only. About $0.10 per bucket per month, and inspection stays at $0 under the 1 GB/month free tier.**
  - The bucket fee ($0.10 per bucket per month) is charged for **every** general purpose bucket in the Region, and you can't exclude buckets from it. Five buckets in us-east-1 cost $0.50 a month.
  - Inspection costs $1/GB, but the **first 1 GB analysed each month is free** (jobs and ASDD combined). Demo-scale intake stays well under that.
  - New accounts get a **30-day free trial** covering ASDD and bucket inventory.
  - A one-time classification job costs the same at this scale. It is deterministic and Terraform-native, but immutable and excluded from the free trial. Run one ad hoc as an exam demo; don't schedule it.
- **Two Macie gaps you have to design around:**
  1. **ASDD and job defaults do not include `NAME`, `ADDRESS`, `PHONE_NUMBER` or `BANK_ACCOUNT_NUMBER`.** The recommended set covers SSN, driver's licence, passport, ITIN, credentials and credit cards. For claim PII you need to configure the ASDD sensitivity inspection template, or give a job custom data identifiers.
  2. **Macie does not read images.** A scanned PDF with no text layer probably yields nothing (not verified). Synthetic, text-based PDFs, or the extracted-text objects, are fine.
- **OpenTofu (hashicorp/aws v6.75.0):**
  - Macie resources: `aws_macie2_account` (`status = "PAUSED"` is a $0 suspend), `aws_macie2_classification_job`, `aws_macie2_custom_data_identifier`, `aws_macie2_classification_export_configuration` and `aws_macie2_findings_filter`.
  - **The provider has no resource for ASDD on/off, its classification scope or its inspection template** (provider issue [#34938](https://github.com/hashicorp/terraform-provider-aws/issues/34938), open since 2023). Drive those through the CLI or API.
  - **`aws_macie2_classification_job` has no `managed_data_identifier_selector` argument**, so jobs created through Terraform always use the RECOMMENDED set plus any custom identifiers.
  - Comprehend PII needs no resources, only IAM. Add a data-access role if you use async jobs.
- **Kill switch:** the existing guard denies `Project`-tagged IAM roles. That stops Comprehend calls, but **not Macie**, which runs under its own service-linked role. To bring Macie to $0, the guard also has to call `macie2:UpdateMacieSession status=PAUSED` (or `aws_macie2_account.status = "PAUSED"`). Macie's spend is cents, so this is about being thorough rather than protecting the budget.
- **Combined: about $0.50–5/month,** and about $0.50 while the Comprehend free tier lasts.

## 1. Amazon Comprehend PII

### 1.1 APIs compared

| API | Mode | Returns | Input limit | Languages | Fit |
|---|---|---|---|---|---|
| `DetectPiiEntities` | Real-time | `Entities[]` with `Type`, `Score`, `BeginOffset`, `EndOffset` | 100 KB UTF-8 | en, es | **Recommended.** Offsets let the pipeline redact in place, and also keep a typed map of what it found (useful for filling fields). |
| `ContainsPiiEntities` | Real-time | `Labels[]` (`Name`, `Score`), with no offsets | 100 KB UTF-8 | en, es, fr, de, it, pt, ar, hi, ja, ko, zh, zh-TW (per API enum) | Cheap triage only. Useless for redaction, and Proof of Loss always contains PII. |
| `StartPiiEntitiesDetectionJob` | Async batch from S3 to S3 | `ONLY_OFFSETS`, or `ONLY_REDACTION` (a redacted copy of the text) | 1 MB per doc, 5 GB per job, at least 500 bytes per job, 10 active jobs per API | en, es | Exam demo of "Comprehend redaction". Too slow and too complex for a per-upload step. |

- Real-time limits: 100 KB maximum document size, with "dynamic throttling" of sync requests and no fixed TPS published in the Developer Guide ([Guidelines and quotas](https://docs.aws.amazon.com/comprehend/latest/dg/guidelines-and-limits.html); [DetectPiiEntities](https://docs.aws.amazon.com/comprehend/latest/APIReference/API_DetectPiiEntities.html); [ContainsPiiEntities](https://docs.aws.amazon.com/comprehend/latest/APIReference/API_ContainsPiiEntities.html)).
- Redaction is async-only. The guide says: "To redact the PII entities in your text, you can use the console or the API to start an asynchronous batch job" ([Detecting PII entities](https://docs.aws.amazon.com/comprehend/latest/dg/how-pii.html)).
- `RedactionConfig` options ([API_RedactionConfig](https://docs.aws.amazon.com/comprehend/latest/APIReference/API_RedactionConfig.html)):
  - `MaskMode` is `MASK` or `REPLACE_WITH_PII_ENTITY_TYPE`.
  - `MaskCharacter` is one of `!@#$%&*`.
  - `PiiEntityTypes` takes a list, or `ALL`.
  - `Mode=ONLY_REDACTION` requires `RedactionConfig.PiiEntityTypes` ([StartPiiEntitiesDetectionJob](https://docs.aws.amazon.com/comprehend/latest/APIReference/API_StartPiiEntitiesDetectionJob.html)).
- The 2026 Comprehend closures cover only topic modelling, event detection and prompt-safety classification. "This does not impact the availability of other Amazon Comprehend features" ([availability change](https://docs.aws.amazon.com/comprehend/latest/dg/comprehend-availability-change.html)).

### 1.2 Entity types that matter for a flood Claim

Source: [Detecting PII entities](https://docs.aws.amazon.com/comprehend/latest/dg/how-pii.html).

| Claim data | Comprehend type | Note |
|---|---|---|
| Insured / claimant name | `NAME` | Excludes titles. Names inside organisations or street names are not tagged as `NAME`. |
| Property / mailing address | `ADDRESS` | Covers street, city, state, ZIP and county. |
| Phone / fax | `PHONE` | |
| Email | `EMAIL` | |
| US bank account (for payment) | `BANK_ACCOUNT_NUMBER` | Typically 10–12 digits. Also matches the last 4 digits alone. |
| Routing number | `BANK_ROUTING` | 9 digits. Also matches the last 4 digits alone. |
| SSN / ITIN | `SSN`, `US_INDIVIDUAL_TAX_IDENTIFICATION_NUMBER` | SSN also matches the last 4 digits alone. |
| Date of loss, signature date | `DATE_TIME` | **This is noise for redaction.** Dates are business data in a Claim, so exclude `DATE_TIME` from what you mask. |
| Card numbers | `CREDIT_DEBIT_NUMBER`, `CVV`, `EXPIRY` | Rare on a Proof of Loss. |
| **NFIP policy number, claim number** | **none** | Not a Comprehend entity type. Use a regex of your own, plus a Macie custom data identifier. |

### 1.3 Pricing

From [Comprehend pricing](https://aws.amazon.com/comprehend/pricing/):

- 1 unit = 100 characters, with a **minimum charge of 3 units (300 characters) per request**.
- Detect PII costs $0.0001 per unit. The page's Example 7 prices 60,000 units at $6.00.
- Contains PII costs $0.000002 per unit. Example 6 prices the same 60,000 units at $0.12.
- **Free tier:** 50K units (5M characters) per API per month, for 12 months from your first Comprehend request. Both Detect PII and Contains PII are eligible.
- The pricing page lists no separate rate for async PII jobs. I am inferring that they bill at the Detect PII unit rate; the page doesn't say so.

Estimate, assuming 10–15K characters of extracted text per document (100–150 units):

| Docs/month | Units (at 150/doc) | DetectPiiEntities after the free tier | While the free tier lasts |
|---|---|---|---|
| 30 | 4,500 | $0.45 | $0 |
| 100 | 15,000 | $1.50 | $0 |
| 300 | 45,000 | $4.50 | $0 |
| 300 at 2× (dev re-runs) | 90,000 | $9.00 | $4.00 |

- The 3-unit minimum doesn't matter when you send one call per document.
- If you split text over 100 KB, each chunk is a separate request, but the extra cost is still nil.

## 2. Amazon Macie

### 2.1 Modes compared

| | Automated sensitive data discovery (ASDD) | Sensitive data discovery job (one-time or scheduled) |
|---|---|---|
| What it does | Evaluates the bucket inventory every day and analyses a **sample** of representative objects. Builds bucket sensitivity scores and a heat map. ([ASDD](https://docs.aws.amazon.com/macie/latest/user/discovery-asdd.html)) | Analyses every eligible object in the selected buckets (or a `sampling_percentage`). You can filter by prefix, extension, size, tag or date. ([Jobs](https://docs.aws.amazon.com/macie/latest/user/discovery-jobs.html)) |
| Default scope | **All** general purpose buckets. You narrow it by excluding buckets (up to 1,000) in the classification scope. ([Defaults](https://docs.aws.amazon.com/macie/latest/user/discovery-asdd-settings-defaults.html)) | Only the buckets you list, or `bucket_criteria`. |
| Results latency | Statistics "can begin to appear within 48 hours". ([Enable ASDD](https://docs.aws.amazon.com/macie/latest/user/discovery-asdd-account-enable.html)) | When the job finishes (minutes at this scale). |
| Determinism | Sampled, so a given object may never be picked. | Deterministic over its scope. |
| Mutability | You can change settings at any time. | **Immutable once created**: "you can't change any settings for a job after you create it". Cancelled jobs can't be restarted. ([CreateClassificationJob](https://docs.aws.amazon.com/macie/latest/APIReference/jobs.html); [Suspend](https://docs.aws.amazon.com/macie/latest/user/macie-suspend-disable.html)) |
| Free trial | Included in the 30-day trial (up to 150 GB). | **Not** included in the trial. ([Pricing](https://aws.amazon.com/macie/pricing/)) |
| Monthly 1 GB free inspection | Yes (shared with jobs). | Yes (shared with ASDD). ([Cost calculations](https://docs.aws.amazon.com/macie/latest/user/account-mgmt-costs-calculations.html)) |
| On by default? | The 2022 launch blog says it is on by default for new Macie customers. The current User Guide only documents enabling it by hand. **Check after `aws_macie2_account` applies:** `aws macie2 get-automated-discovery-configuration`. ([Launch blog](https://aws.amazon.com/blogs/aws/automated-data-discovery-for-amazon-macie/)) | n/a |
| OpenTofu | **No resource** ([#34938](https://github.com/hashicorp/terraform-provider-aws/issues/34938)). Use `aws macie2 update-automated-discovery-configuration`, `update-classification-scope` and `update-sensitivity-inspection-template`. | `aws_macie2_classification_job`. |

### 2.2 Pricing (us-east-1)

From [Macie pricing](https://aws.amazon.com/macie/pricing/) and [Understanding estimated usage costs](https://docs.aws.amazon.com/macie/latest/user/account-mgmt-costs-calculations.html):

| Dimension | Rate | Note |
|---|---|---|
| Bucket inventory and monitoring (preventative control monitoring) | **$0.10 per bucket per month**, prorated daily | Charged for every general purpose bucket in the account and Region, up to 10,000. The classification scope doesn't change it. Pricing Example 1: 15 empty buckets = $1.50. |
| Object monitoring (ASDD only) | $0.01 per 100K objects per month, prorated daily | Counts all objects in all general purpose buckets. Negligible here. |
| Data inspection (ASDD and jobs) | **$1/GB** of uncompressed data analysed | **The first 1 GB a month is free**, combined across ASDD and jobs, with no rollover. Objects Macie can't analyse aren't charged. |
| S3 requests | Standard S3 GET/LIST charges | Negligible at this scale. |
| 30-day free trial | ASDD and bucket inventory, up to 150 GB inspected | Jobs are excluded. |
| Suspended (`PAUSED`) | **$0**: "You aren't charged for using Macie in the Region while it's suspended" | Suspending cancels all jobs. Findings are kept for 90 days. ([Suspend](https://docs.aws.amazon.com/macie/latest/user/macie-suspend-disable.html)) |
| Discovery-results repository (optional) | A customer managed KMS key at $1/month, plus S3 storage | Without it, Macie keeps results for 90 days. Findings are visible either way. ([Results repository](https://docs.aws.amazon.com/macie/latest/user/discovery-results-repository-s3.html)) **Skip it for the demo**, or reuse an existing CMK. |

Estimate, assuming about 5 buckets in us-east-1 (state, intake, web assets, logs and similar):

| Item | Month 1 (trial) | Steady state |
|---|---|---|
| Bucket monitoring | $0 | $0.50 |
| ASDD object monitoring | $0 | <$0.01 |
| Inspection (300 PoL PDFs × ~0.5 MB ≈ 0.15 GB, and ASDD only samples) | $0 | $0 (<1 GB free) |
| One ad-hoc `ONE_TIME` job over the intake bucket (<1 GB) | $0 (within the 1 GB free tier) | $0 |
| **Total** | **~$0** | **~$0.50** |

The only real risk is ASDD's default "all buckets" scope sampling a large logs bucket past 1 GB. Excluding every bucket except intake removes that risk.

### 2.3 What Macie can and cannot see

From [Supported storage and formats](https://docs.aws.amazon.com/macie/latest/user/discovery-supported-storage.html) and [Quotas](https://docs.aws.amazon.com/macie/latest/user/macie-quotas.html):

- **Formats it reads:** PDF, DOC/DOCX, XLS/XLSX, CSV, JSON/JSONL, TXT, Parquet, Avro, and gz/zip/tar archives. The PDF size limit is 1,024 MB.
- **It skips:** images, audio and video ("Macie doesn't analyze data in images"); Glacier Deep Archive; and Express One Zone/directory buckets.
- **Scanned PDFs:** a scanned Proof of Loss with no text layer is probably unreadable to Macie. I couldn't find any statement that Macie runs OCR. Generate synthetic Proof of Loss PDFs with a real text layer.
- **Default identifiers:** the default ASDD set and the recommended job set contain credentials, credit card numbers, driver's licences, passports, national IDs, SSN and ITIN. **They don't include NAME, ADDRESS, PHONE_NUMBER, BANK_ACCOUNT_NUMBER or DATE_OF_BIRTH.** Those identifiers exist; they are just outside the default set ([ASDD defaults](https://docs.aws.amazon.com/macie/latest/user/discovery-asdd-settings-defaults.html); [Recommended for jobs](https://docs.aws.amazon.com/macie/latest/user/discovery-jobs-mdis-recommended.html)).
  - For ASDD, add them through the sensitivity inspection template (API or CLI).
  - For a job, the API accepts `managedDataIdentifierSelector=INCLUDE` plus `managedDataIdentifierIds`, **but the Terraform resource doesn't expose those arguments.** From Terraform, use `custom_data_identifier_ids` (for example, an NFIP policy-number regex), or create the job with the CLI.
- **The demo story that works:** raw Proof of Loss objects in the intake bucket *should* produce findings. The more useful check is a Macie job over the redacted-text prefix that finds **nothing**. That shows Comprehend redaction at rest, checked independently by Macie.

## 3. OpenTofu surface

Provider: `hashicorp/aws` v6.75.0, the same provider OpenTofu uses. I checked the docs in `website/docs/r/` and the source in `internal/service/macie2/`.

| Need | Resource | Gotcha |
|---|---|---|
| Enable or suspend Macie | `aws_macie2_account` (`status` = `ENABLED` or `PAUSED`, `finding_publishing_frequency`) | Destroying it calls `DisableMacie`, which deletes Macie data. Prefer `PAUSED` as the off switch. |
| One-time or scheduled job | `aws_macie2_classification_job` (`job_type`, `s3_job_definition`, `sampling_percentage`, `custom_data_identifier_ids`, `job_status`) | Almost every argument is `ForceNew` because the API is immutable. Destroy only sets the job to `CANCELLED`, since the API has no delete. There is no managed-identifier selector, so jobs get RECOMMENDED plus custom identifiers. |
| Policy or claim number pattern | `aws_macie2_custom_data_identifier` | Up to 30 per job. |
| Long-term results | `aws_macie2_classification_export_configuration` | Needs a customer managed symmetric KMS key ($1/month). Optional. |
| Suppress expected findings | `aws_macie2_findings_filter` | Useful for muting "intake bucket contains PII". |
| ASDD status, scope, inspection template | **none** | Provider issue [#34938](https://github.com/hashicorp/terraform-provider-aws/issues/34938) is open. Use a `mise` task or a `terraform_data` resource with a `local-exec` provisioner running the `aws macie2` CLI. |
| Comprehend PII | **none** (stateless API) | Grant `comprehend:DetectPiiEntities` (plus `ContainsPiiEntities` if you use it) to the pipeline role. Async jobs also need a role trusted by `comprehend.amazonaws.com` with S3 read and write, plus `iam:PassRole`. I didn't check whether the sync PII actions support resource-level permissions, so expect `Resource: "*"`. |

## 4. Recommendation

1. **Comprehend in the pipeline:** call `DetectPiiEntities` once per Proof of Loss (en). Mask the returned spans in code, except `DATE_TIME`. Use the typed spans to auto-fill claim fields where it helps. Run a regex of your own for policy and claim numbers. Cost: about $0 while the free tier lasts, then about $0.45–4.50 a month.
2. **Optionally, once, for the exam:** run a `StartPiiEntitiesDetectionJob` with `ONLY_REDACTION` over a prefix to show the managed redaction path. Cost: cents.
3. **Macie, outside the pipeline:** set `aws_macie2_account` to `ENABLED`. Keep ASDD on, with a classification scope that excludes every bucket except intake. Through the CLI, add an inspection template with NAME, ADDRESS, PHONE_NUMBER and BANK_ACCOUNT_NUMBER, plus a custom data identifier for the policy number. Run an ad-hoc `ONE_TIME` job over the redacted prefix when you want a deterministic "no findings" proof. Cost: about $0.50 a month (the bucket fee), with inspection inside the 1 GB free tier.
4. **Kill switch:** add `macie2:UpdateMacieSession PAUSED` to the cost-guard run, because the role-deny guard doesn't reach Macie's service-linked role.

**Total: about $0.50 a month while the Comprehend free tier lasts, and about $1–5 a month after it.** That is well under $30.

## Sources

- [Amazon Macie pricing](https://aws.amazon.com/macie/pricing/)
- [Macie: understanding estimated usage costs](https://docs.aws.amazon.com/macie/latest/user/account-mgmt-costs-calculations.html)
- [Macie: performing automated sensitive data discovery](https://docs.aws.amazon.com/macie/latest/user/discovery-asdd.html) · [enabling](https://docs.aws.amazon.com/macie/latest/user/discovery-asdd-account-enable.html) · [disabling](https://docs.aws.amazon.com/macie/latest/user/discovery-asdd-account-disable.html) · [prerequisites](https://docs.aws.amazon.com/macie/latest/user/discovery-asdd-account-configure-prereqs.html) · [default settings](https://docs.aws.amazon.com/macie/latest/user/discovery-asdd-settings-defaults.html)
- [Macie: running sensitive data discovery jobs](https://docs.aws.amazon.com/macie/latest/user/discovery-jobs.html) · [recommended managed data identifiers](https://docs.aws.amazon.com/macie/latest/user/discovery-jobs-mdis-recommended.html)
- [Macie API: CreateClassificationJob](https://docs.aws.amazon.com/macie/latest/APIReference/jobs.html) · [automated discovery configuration](https://docs.aws.amazon.com/macie/latest/APIReference/automated-discovery-configuration.html)
- [Macie: supported storage classes and formats](https://docs.aws.amazon.com/macie/latest/user/discovery-supported-storage.html) · [quotas](https://docs.aws.amazon.com/macie/latest/user/macie-quotas.html) · [results repository](https://docs.aws.amazon.com/macie/latest/user/discovery-results-repository-s3.html) · [suspending Macie](https://docs.aws.amazon.com/macie/latest/user/macie-suspend-disable.html)
- [AWS News Blog: Automated data discovery for Amazon Macie](https://aws.amazon.com/blogs/aws/automated-data-discovery-for-amazon-macie/) (source for "on by default for new customers")
- [Amazon Comprehend pricing](https://aws.amazon.com/comprehend/pricing/)
- [Comprehend: detecting PII entities](https://docs.aws.amazon.com/comprehend/latest/dg/how-pii.html) · [guidelines and quotas](https://docs.aws.amazon.com/comprehend/latest/dg/guidelines-and-limits.html) · [feature availability change](https://docs.aws.amazon.com/comprehend/latest/dg/comprehend-availability-change.html)
- [Comprehend API: DetectPiiEntities](https://docs.aws.amazon.com/comprehend/latest/APIReference/API_DetectPiiEntities.html) · [ContainsPiiEntities](https://docs.aws.amazon.com/comprehend/latest/APIReference/API_ContainsPiiEntities.html) · [StartPiiEntitiesDetectionJob](https://docs.aws.amazon.com/comprehend/latest/APIReference/API_StartPiiEntitiesDetectionJob.html) · [RedactionConfig](https://docs.aws.amazon.com/comprehend/latest/APIReference/API_RedactionConfig.html)
- hashicorp/aws provider docs: [`aws_macie2_account`](https://github.com/hashicorp/terraform-provider-aws/blob/main/website/docs/r/macie2_account.html.markdown), [`aws_macie2_classification_job`](https://github.com/hashicorp/terraform-provider-aws/blob/main/website/docs/r/macie2_classification_job.html.markdown), [`aws_macie2_classification_export_configuration`](https://github.com/hashicorp/terraform-provider-aws/blob/main/website/docs/r/macie2_classification_export_configuration.html.markdown)
- hashicorp/aws provider source: [classification_job.go](https://github.com/hashicorp/terraform-provider-aws/blob/main/internal/service/macie2/classification_job.go) (delete = cancel; no managed identifier selector), [account.go](https://github.com/hashicorp/terraform-provider-aws/blob/main/internal/service/macie2/account.go) (delete = `DisableMacie`), and issue [#34938](https://github.com/hashicorp/terraform-provider-aws/issues/34938)
