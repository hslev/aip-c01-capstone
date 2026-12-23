# Bedrock Data Automation custom blueprints for one form

Research for [#93](https://github.com/hslev/aip-c01-capstone/issues/93), a child of map [#91](https://github.com/hslev/aip-c01-capstone/issues/91). Researched 2026-12-23 against the Amazon Bedrock User Guide (BDA chapters), the `bedrock-data-automation` and `bedrock-data-automation-runtime` API references, the Step Functions Developer Guide, the Bedrock and Textract pricing pages, and the `hashicorp/terraform-provider-aws` docs and CHANGELOG. Capstone context: us-east-1, $30/month, OpenTofu with `hashicorp/aws ~> 6.75`, Python Lambdas, Step Functions. The workload is one form type (the NFIP flood Proof of Loss) with one custom blueprint, and an Adjuster reviews each field with its confidence and location.

## TL;DR

- **Blueprint model.** A blueprint is a JSON Schema-style document, at most 100,000 characters. It has a top-level `class`, `description`, `type: "object"`, `properties`, and optionally `definitions`. Each leaf field has a `type` (`string`, `number`, `boolean`, or `array` of string or number), an `inferenceType` (`explicit` = read it off the page, `inferred` = derive or transform it), and a natural-language `description`/`instruction`. Tables are `type: "array"` with `items: {"$ref": "#/definitions/ROW"}`, up to 15 columns. Groups are nested objects. Custom types are reusable `definitions`, up to 30 per blueprint. An async blueprint can have up to 100 leaf fields (15 for the sync API).
- **Invocation and completion.** Call `InvokeDataAutomationAsync` with the input S3 URI, an output S3 prefix, the project ARN (or the blueprint ARNs directly), and the **required** `dataAutomationProfileArn` `arn:aws:bedrock:us-east-1:<acct>:data-automation-profile/us.data-automation-v1`. It returns an `invocationArn`. Completion comes either from polling `GetDataAutomationStatus` (`Created | InProgress | Success | ServiceError | ClientError`) or from EventBridge events on the default bus (`source: aws.bedrock`, detail-type `Bedrock Data Automation Job Succeeded` / `... Failed With Client Error` / `... Failed With Service Error`). EventBridge delivery is best effort.
- **Step Functions fit.** BDA is **not** an optimized integration, so there is no `.sync`. The AWS SDK integration (`arn:aws:states:::aws-sdk:bedrockdataautomationruntime:invokeDataAutomationAsync`) supports Request Response and `.waitForTaskToken`, but BDA has no field that would carry a task token back. That leaves two patterns. **(a)** Invoke, then a Wait → `getDataAutomationStatus` → Choice polling loop. This is the simplest and the recommendation for the walking skeleton. **(b)** A Lambda `.waitForTaskToken` task that starts the job and stores `invocation id → token`, plus an EventBridge rule that calls `SendTaskSuccess`/`SendTaskFailure` from a Lambda. Pattern (b) still needs a timeout as a fallback, because delivery is best effort.
- **Confidence and location exist per field.** Custom output `result.json` has `inference_result` (values shaped like the blueprint) and `explainability_info`, which mirrors it. Every leaf has `confidence` (0–1), `success`, `value`, `type`, and `geometry: [{page (1-based), boundingBox {left, top, width, height} as page fractions}]`. Lists and groups have no score of their own; only their leaves do. That is exactly what an Adjuster review screen needs.
- **Price.** Custom output for documents costs **$0.040 per page** for a blueprint with 30 fields or fewer, plus $0.0005 per page for each field above 30 (40 fields cost $0.045 per page). Standard output costs $0.010 per page. A two-page Proof of Loss with up to 30 fields costs $0.08. 100 test documents a month cost $8, a large slice of the $30 budget, so keep cloud-tier runs small and keep the blueprint at 30 fields or fewer.
- **us-east-1.** Supported. The us-east-1 profile routes within us-east-1/us-east-2/us-west-1/us-west-2 (cross-Region inference is mandatory for BDA, at no extra cost).
- **OpenTofu.** `aws_bedrockdataautomation_blueprint` and `aws_bedrockdataautomation_project` (plus `aws_bedrockdataautomation_library`) were added in **hashicorp/aws 6.72.0** (2026-11-04). The repo's `~> 6.75` already covers them. There is no blueprint-version resource.
- **Testing.** Floci does not emulate BDA (it is absent from floci.io/aws), and moto lists both BDA services as unimplemented. Real BDA behaviour can therefore only be exercised in the `cloud` tier. Nothing found changes that. Everything around BDA can still run offline: blueprint JSON validation, the `result.json` → domain mapping against recorded fixtures, and the state-machine branches via Step Functions TestState or Floci mocks.
- **Surfaced:** **Amazon Textract Insights** reached GA on 2026-11-20. It uses the same blueprint and project model and the same `inference_result`/`explainability_info` output, at the same $40 per 1,000 pages for custom extraction. It's worth an ADR-level note, but it doesn't change this answer (see the last section).

## 1. Defining a blueprint

### Shape

Blueprints are AWS resources with their own ID and ARN. You can create them from the console prompt, by hand, or as JSON through the API ([Blueprints](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-blueprint-info.html), [CreateBlueprint](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_data-automation_CreateBlueprint.html)). The schema is passed as a JSON string. A complete document example from AWS ([Textract Insights confidence best practice](https://docs.aws.amazon.com/textract/latest/dg/insights-confidence-score-best-practice.html), which uses the same schema dialect) looks like this:

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "description": "A vendor invoice with payment status and a signed receipt section",
  "class": "Invoice",
  "type": "object",
  "properties": {
    "invoice_date_iso": {
      "type": "string",
      "inferenceType": "explicit",
      "description": "The value under the Invoice date label, in YYYY-MM-DD format"
    },
    "payment_terms_days": {
      "type": "number",
      "inferenceType": "inferred",
      "description": "The number of days from the invoice date to the due date"
    },
    "paid_in_full": {
      "type": "boolean",
      "inferenceType": "explicit",
      "description": "Is the Paid in full checkbox under Payment status marked?"
    }
  }
}
```

The BDA CLI guide uses the same shape with `instruction` in place of `description` ([BDA CLI](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-cli-guide.html)). Older pages capitalise `"Explicit"`/`"Inferred"` ([Creating blueprints for extraction](https://docs.aws.amazon.com/bedrock/latest/userguide/idp-cases-extraction.html)). The docs are inconsistent here, so pick one spelling (lowercase, as in the CLI guide) and pin it with a cloud-tier test.

### Field building blocks ([Blueprints](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-blueprint-info.html), [Creating blueprints for extraction](https://docs.aws.amazon.com/bedrock/latest/userguide/idp-cases-extraction.html))

| Concept | How it is expressed | Notes |
|---|---|---|
| Basic field | `"name": {"type", "inferenceType", "description"}` | Types: string, number, boolean, array of string, array of number. Names can't contain `/`. |
| Explicit vs inferred | `inferenceType` | Explicit = "clearly stated information that can be seen in the document". Inferred/implicit = information "transformed from how they appear" (e.g. stripping dashes from an SSN). Image blueprints only allow inferred ([bda-idp](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-idp.html)). |
| Table | `"T": {"type": "array", "items": {"$ref": "#/definitions/ROW"}}` + `definitions.ROW.properties` | At most 15 sub-fields per table. |
| Group | A nested object of fields | Its leaves are addressed as `group/field`; the AWS GA blog parser splits on `/`. |
| Custom type | A reusable entry in `definitions` (e.g. `Address`) | At most 30 custom-type fields per blueprint. |
| Field description | Natural-language guidance on location, format and normalisation | 300 characters per the walkthrough, 600 per the quota table. The quota table is the authoritative one. |

### Limits ([BDA prerequisites and limits](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-limits.html))

| Limit | Value |
|---|---|
| Blueprint size | 100,000 characters (JSON) |
| Leaf fields per blueprint | 100 (async); 15 for the sync `InvokeDataAutomation` |
| List leaf fields | 30 |
| Field name / blueprint name | 60 characters each |
| Field description (document) | 600 characters |
| Blueprints per project / per account | 40 / 1,000 |
| Projects per account | 100 |
| Blueprint versions | 100 |
| Async document | Up to 500 MB. Up to 3,000 pages with the splitter (20 in the console). PDF, TIFF, JPEG, PNG, DOC, DOCX. Handwriting supported. Minimum text height 15 px (about 8 pt at 150 DPI). English, German, Spanish, French, Italian, Portuguese. |

### Versions and stages

`CreateBlueprintVersion` makes an immutable snapshot, and a project or invocation can pin `blueprintVersion` and `blueprintStage` (`DEVELOPMENT | LIVE`) ([bda-idp](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-idp.html), [CreateDataAutomationProject](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_data-automation_CreateDataAutomationProject.html)).

### For the Proof of Loss

Model checkboxes as `boolean` (`explicit`, phrased as a question). Model amounts as `number` with "without a currency symbol" in the description. Normalised dates are `explicit` strings with the format in the description, and computed totals are `inferred`. AWS's own example shows that checkbox and handwritten fields score lowest (0.56–0.66), and that typed, labelled fields score 0.95–0.98 ([confidence best practice](https://docs.aws.amazon.com/textract/latest/dg/insights-confidence-score-best-practice.html)). Expect the Adjuster's work to concentrate on those fields.

## 2. Invoking it asynchronously

### Resources

- A **project** (`CreateDataAutomationProject`) holds the standard output config and a list of blueprints. Only `projectName` and `standardOutputConfiguration` are required. `projectType` is `ASYNC | SYNC`, and an ASYNC project only works with `InvokeDataAutomationAsync` ([API](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_data-automation_CreateDataAutomationProject.html), [CLI guide](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-cli-guide.html)).
- You can instead pass `blueprints[]` directly on the invoke call, up to 40, with no project ([InvokeDataAutomationAsync](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_data-automation-runtime_InvokeDataAutomationAsync.html)). A project is still the cleaner IaC unit.

### The call ([InvokeDataAutomationAsync](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_data-automation-runtime_InvokeDataAutomationAsync.html))

```json
{
  "inputConfiguration":  { "s3Uri": "s3://in-bucket/uploads/claim-123/pol.pdf" },
  "outputConfiguration": { "s3Uri": "s3://out-bucket/bda/" },
  "dataAutomationConfiguration": { "dataAutomationProjectArn": "arn:aws:bedrock:us-east-1:<acct>:data-automation-project/<id>", "stage": "LIVE" },
  "dataAutomationProfileArn": "arn:aws:bedrock:us-east-1:<acct>:data-automation-profile/us.data-automation-v1",
  "notificationConfiguration": { "eventBridgeConfiguration": { "eventBridgeEnabled": true } },
  "clientToken": "<idempotency key, 1-256 chars [a-zA-Z0-9-]>"
}
```

- `inputConfiguration`, `outputConfiguration` and `dataAutomationProfileArn` are required. The response is `{"invocationArn": "arn:aws:bedrock:us-east-1:<acct>:data-automation-invocation/<id>"}`.
- Optional parameters: `encryptionConfiguration` (`kmsKeyId`, `kmsEncryptionContext`), and up to 200 `tags`.
- Use `clientToken` to make retries from Step Functions idempotent. Deriving it from the claim and document ID works.

### Cross-Region profile ([Cross Region support](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-cris.html))

BDA *requires* a cross-Region inference profile. In us-east-1 that is `us.data-automation-v1`, which routes to us-east-1, us-east-2, us-west-1 and us-west-2 at no extra cost. The IAM `bedrock:InvokeDataAutomationAsync` grant must list the profile ARN in **all four** Regions, as in AWS's example policy. It also needs the project ARN, plus `bedrock:GetDataAutomationStatus` on `data-automation-invocation/*`. An AWS Builder Step Functions sample grants `data-automation-project/*`, `data-automation-profile/*` and `data-automation-invocation/*` together with S3 access ([AWS Builder sample](https://builder.aws.com/content/36NrO29pD76FscPGHZpQ6XruENk/analyze-call-recordings-at-scale-with-aws-bedrock-data-automation)). That sample is community content, so verify least-privilege S3/KMS needs on the first cloud run.

### Completion signal

- **Polling.** `GetDataAutomationStatus(invocationArn)` returns `status` (`Created | InProgress | Success | ServiceError | ClientError`), `errorType`, `errorMessage`, and `outputConfiguration.s3Uri`, which is "the path of the output metadata object" (`job_metadata.json`) ([API](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_data-automation-runtime_GetDataAutomationStatus.html)). The CLI guide's example output uses different values (`COMPLETED`, `FAILED` ...) ([CLI guide](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-cli-guide.html)). The API reference is authoritative, so branch on `Success`/`ServiceError`/`ClientError` and pin this with a cloud test.
- **EventBridge.** Events go to the **default bus** with `source: aws.bedrock`. The detail-types are `Bedrock Data Automation Job Created`, `... Job Succeeded`, `... Job Failed With Client Error` and `... Job Failed With Service Error`, and delivery is **best effort** ([EventBridge Bedrock events](https://docs.aws.amazon.com/eventbridge/latest/ref/events-ref-bedrock.html)). The sample detail ([How EventBridge for Bedrock works](https://docs.aws.amazon.com/bedrock/latest/userguide/monitoring-eventbridge-how-it-works.html)) is:

  ```json
  "detail": { "job_id": "25010344-...", "job_status": "SUCCESS", "semantic_modality": "Document",
              "input_s3_object": {"s3_bucket": "...", "name": "key/name"},
              "output_s3_location": {"s3_bucket": "...", "name": "key"}, "error_message": "" }
  ```

  `resources` is empty, so a rule has to filter on `detail`. The docs don't state that `job_id` equals the trailing ID of `invocationArn`; correlating the two is an assumption to verify. Correlating on `input_s3_object.name` (a per-document key) is a safe fallback.

### Output layout

`job_metadata.json` lists `output_metadata[].segment_metadata[]`. When `custom_output_status == "MATCH"`, `custom_output_path` points at the custom `result.json`, and `standard_output_path` points at the standard output. This is the parsing flow in AWS's GA blog code ([AWS News Blog, BDA GA](https://aws.amazon.com/blogs/aws/get-insights-from-multimodal-content-with-amazon-bedrock-data-automation-now-generally-available/)). Read the metadata file and don't hard-code the `<id>/0/custom_output/0/result.json` path. Check that `matched_blueprint.name` is the Proof of Loss blueprint, and treat a non-MATCH as "not a Proof of Loss" (a domain outcome, not an error).

### Step Functions integration

- The SDK resources are `arn:aws:states:::aws-sdk:bedrockdataautomationruntime:<apiAction>` and `...:bedrockdataautomation:<apiAction>`, with exception prefix `BedrockDataAutomationRuntime` ([SDK integrations list](https://docs.aws.amazon.com/step-functions/latest/dg/supported-services-awssdk.html)). Parameters are PascalCase in ASL.
- SDK integrations support **Request Response** (Standard and Express) and **`.waitForTaskToken`** (Standard only). They do **not** support `.sync`. `.waitForTaskToken` with an SDK integration requires "the API you use must have a parameter field in which to place the task token" ([integration patterns](https://docs.aws.amazon.com/step-functions/latest/dg/connect-to-resource.html)). BDA has no such field. `tags` might hold one, but tags are limited to 256-character values and that would be a hack.
- **Pattern A, polling.** `StartExtraction` (SDK `invokeDataAutomationAsync`) → `Wait 10–20 s` → `GetStatus` (SDK `getDataAutomationStatus`) → `Choice` on `Status` (`Success` → map result; `ClientError`/`ServiceError` → fail branch; otherwise loop), with a max-iterations guard.
  - Each loop is about 3 state transitions, and Standard workflows get 4,000 free transitions a month, then $0.025 per 1,000 (per the [emulation research](https://github.com/hslev/aip-c01-capstone/blob/research/aws-test-emulation/research/aws-test-emulation.md)). That makes the cost negligible.
  - No extra infrastructure.
- **Pattern B, callback.**
  1. A Lambda task with `.waitForTaskToken` calls `InvokeDataAutomationAsync(eventBridgeEnabled=true)` and writes `{job id or input key → task token}` to DynamoDB.
  2. An EventBridge rule on the three terminal detail-types targets a Lambda that looks up the token and calls `SendTaskSuccess`/`SendTaskFailure`.
  3. Set `HeartbeatSeconds`/`TimeoutSeconds` as a fallback, because events are best effort. A timeout could then fall through to a single `GetDataAutomationStatus` check.

  Pattern B is more event-driven and closer to the exam's "event-driven" story, but it has three more moving parts and the unverified `job_id` correlation.
- **Recommendation:** Pattern A for the walking skeleton. It is fully exercisable with Step Functions mocks, and Pattern B can be adopted later without changing the domain.

## 3. Per-field confidence and bounding boxes: yes

The custom output `result.json` has these top-level keys: `matched_blueprint` {`arn`, `name`, `confidence`}, `document_class` {`type`}, `split_document` {`page_indices`, 0-based}, `inference_result`, and `explainability_info`. The authoritative field reference is published on the Textract Insights pages, which use the identical format ([custom extraction result.json reference](https://docs.aws.amazon.com/textract/latest/dg/insights-custom-extraction.html), [confidence best practice](https://docs.aws.amazon.com/textract/latest/dg/insights-confidence-score-best-practice.html)). For BDA itself, the Bedrock guide confirms the per-field "Confidence score" and "Page Number" ([Blueprints](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-blueprint-info.html)), and AWS's GA code reads `explainability_info[0][group][field]['confidence']` ([GA blog](https://aws.amazon.com/blogs/aws/get-insights-from-multimodal-content-with-amazon-bedrock-data-automation-now-generally-available/)). An aws-samples repo draws BDA custom-output `geometry` boxes on PDF pages and notes `page` is 1-based ([aws-samples/ocr-with-aws-ai-services](https://github.com/aws-samples/ocr-with-aws-ai-services)).

```json
"explainability_info": [ {
  "employer_info": {
    "employer_name": {
      "success": true, "confidence": 0.903, "type": "string", "value": "Example Corp",
      "geometry": [ { "page": 1,
                      "boundingBox": { "top": 0.1274, "left": 0.0660, "width": 0.1928, "height": 0.0100 },
                      "word_references": [ { "word_index": 29, "page_index": 0 } ] } ]
} } } ]
```

- `explainability_info` is an **array** whose element mirrors `inference_result`. Follow the same path, including list indexes.
- Every **leaf** has `confidence` (0–1), `success`, `type`, `value` and `geometry[]`. Lists and custom types have no score of their own.
- A field can have **several** geometry entries. A derived field points at all of its source values (e.g. `payment_terms_days` has two boxes). Model geometry as a list, not a single box.
- A field that wasn't found returns `""`, not null. The domain has to map `""` to "absent", which is distinct from a low-confidence value.
- `page` is 1-based, while `split_document.page_indices` and `word_references.page_index` are 0-based.
- The Bedrock walkthrough says audio and image blueprints don't return confidence ([Blueprints](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-blueprint-info.html)). Documents do.
- AWS is explicit that confidence is "a ranking signal", not a calibrated probability. It advises tuning a threshold on your own sample, possibly per field (e.g. a lower bar for checkboxes) ([confidence best practice](https://docs.aws.amazon.com/textract/latest/dg/insights-confidence-score-best-practice.html)). This supports an Adjuster review screen that shows every field with its confidence, rather than auto-accepting.
- The project's standard-output `boundingBox` setting (`standardOutputConfiguration.document.extraction.boundingBox.state`) governs **standard** output element and word boxes ([Documents output](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-output-documents.html)). Custom-output geometry comes through `explainability_info` regardless. Turn it on anyway (it costs nothing extra on the custom-output price) and confirm on the first cloud run.

## 4. Pricing, quotas, availability

### Price ([Amazon Bedrock pricing](https://aws.amazon.com/bedrock/pricing/), Data Automation examples)

| Output | Price |
|---|---|
| Documents, custom output, 30 fields or fewer | **$0.040 per page** |
| Each field above 30 | +$0.0005 per page (40 fields = $0.045 per page) |
| Documents, standard output | $0.010 per page |
| Images, custom | $0.005 per image (30 fields or fewer) |

The page shows these rates in worked examples, not in a rate table. It doesn't say whether a custom-output page is also billed for standard output. Assume $0.04 per page all-in, and check Cost Explorer after the first runs. No BDA free tier is stated. Blueprint instruction optimization pricing isn't on the page.

### Budget

The NFIP Proof of Loss is a short form. At 2 pages and 30 fields or fewer, it costs $0.08 per document. A cloud-tier suite of about 5 documents per run costs $0.40. Running nightly would come to about $12/month, so run it on demand or weekly instead.

### Quotas

See the limits table in section 1. The BDA limits page has no concurrency or TPS figures. Read them from Service Quotas in the account before load testing; the skeleton won't hit them.

### Availability

BDA is available in us-east-1 with the `us.data-automation-v1` profile ([CRIS](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-cris.html)). Requests and results may be processed in the other three US Regions; data stays stored in the source Region.

## 5. OpenTofu resources

From the `hashicorp/terraform-provider-aws` [CHANGELOG](https://github.com/hashicorp/terraform-provider-aws/blob/main/CHANGELOG.md), **6.72.0 (November 4, 2026)**, which added these as new resources and list resources:

- `aws_bedrockdataautomation_blueprint`
- `aws_bedrockdataautomation_project`
- `aws_bedrockdataautomation_library` (custom vocabulary, audio only; not needed)

Minimum provider version: **6.72.0**. The repo's `~> 6.75` already satisfies it (6.75.0 was released 2026-12-03).

### `aws_bedrockdataautomation_blueprint` ([docs](https://github.com/hashicorp/terraform-provider-aws/blob/main/website/docs/r/bedrockdataautomation_blueprint.html.markdown))

- **Required:** `name` (ForceNew), `schema` (a JSON string; use `jsonencode(...)` or `file("...json")`), `type` (`DOCUMENT | IMAGE | AUDIO | VIDEO`, ForceNew).
- **Optional:** `encryption_configuration { kms_key_id, kms_encryption_context }`, `tags`, `region`.
- **Exports:** `arn`, `blueprint_stage` (computed only), `creation_time`, `last_modified_time`.
- **Import:** by ARN.

There is **no blueprint-version resource**. Keep the schema as a checked-in `.json` file, loaded with `file()` so the same file feeds offline validation tests, and reference it from the project by ARN and stage.

### `aws_bedrockdataautomation_project` ([docs](https://github.com/hashicorp/terraform-provider-aws/blob/main/website/docs/r/bedrockdataautomation_project.html.markdown))

```hcl
resource "aws_bedrockdataautomation_project" "proof_of_loss" {
  name = "proof-of-loss"
  type = "ASYNC" # default; ForceNew

  standard_output_configuration {
    document {
      extraction {
        bounding_box { state = "ENABLED" }
        granularity  { types = ["PAGE"] }
      }
      output_format {
        additional_file_format { state = "DISABLED" }
        text_format            { types = ["MARKDOWN"] }
      }
    }
  }

  custom_output_configuration {
    blueprint {
      blueprint_arn   = aws_bedrockdataautomation_blueprint.proof_of_loss.arn
      blueprint_stage = "LIVE"
    }
  }
}
```

Other blocks:

- `override_configuration` holds per-modality `modality_processing`, `sensitive_data_configuration`, the document `splitter`, and `modality_routing`.
- `custom_output_configuration.document.fallback_blueprint` is also available.
- `project_stage` and `status` are exports, not arguments.

Disabling the other modalities in `override_configuration` keeps a stray JPEG upload from running image processing.

### Gotcha

The blueprint resource only *exports* `blueprint_stage`, while the project block asks for `blueprint_stage = "LIVE"`. Check on first apply that a freshly created blueprint is usable at `LIVE`. If it isn't, reference the stage the blueprint exports.

## 6. Can it be tested only in the `cloud` tier?

For BDA itself, yes. Nothing found changes that.

- **Floci:** its service catalogue lists Bedrock + Runtime (1.5.4) and AgentCore (1.7.0), but no Data Automation ([floci.io/aws](https://floci.io/aws/)). This matches the earlier [emulation research](https://github.com/hslev/aip-c01-capstone/blob/research/aws-test-emulation/research/aws-test-emulation.md).
- **moto:** `bedrock-data-automation` and `bedrock-data-automation-runtime` are under "Unimplemented" ([IMPLEMENTATION_COVERAGE.md](https://github.com/getmoto/moto/blob/master/IMPLEMENTATION_COVERAGE.md)).
- **LocalStack:** ruled out by the emulation research (cost and tiers).

What *can* stay offline:

1. **Blueprint schema.** Validate the checked-in JSON against the documented limits (60-character names, 600-character descriptions, 30 fields or fewer to stay in the base price, at most 15 table columns, no `/` in names) in a unit test.
2. **Output mapping.** Map `job_metadata.json` → `result.json` → domain fields (confidence, geometry list, `""` → absent, 1-based pages) against **recorded fixtures**. Record a real `result.json` once in the cloud tier and commit it. Synthetic, PII-free sample forms only.
3. **Orchestration.** Cover the Wait/GetStatus/Choice loop, including `ClientError`/`ServiceError`/no-MATCH branches, with the Step Functions TestState API and mocked SDK results, or Floci's `SFN_MOCK_CONFIG` (Floci caps waits at 30 s).
4. **Adapter.** Test the thin boto3 adapter call shapes with a stubbed client (`botocore.stub.Stubber`); moto can't help here.
5. **Cloud tier.** Run one or two real documents end to end. This is the only place that proves IAM (the four-Region profile ARNs), S3 access, the status enum, the EventBridge payload and `job_id` correlation, and actual confidence values.

## 7. Surfaced: Amazon Textract Insights

During the research, AWS's own documentation for **Amazon Textract Insights** (GA 2026-11-20, documents only) turned out to describe the same project, blueprint, splitter and `inference_result`/`explainability_info` model. It has public blueprints, `arn:aws:textract:<region>:aws:blueprint/...`, and writes custom results to `<prefix>/<job-id>/<asset-id>/custom/<n>/result.json` ([Textract Insights custom extraction](https://docs.aws.amazon.com/textract/latest/dg/insights-custom-extraction.html)).

Its pricing ([Textract pricing](https://aws.amazon.com/textract/pricing/)):

- Custom blueprint extraction costs **$40 per 1,000 pages** for 30 fields, the same as BDA.
- Extra fields cost $0.50 per 1,000 pages each (description of 120 characters or fewer) or $1.25 (121–600 characters).
- Extraction alone costs $8.50 per 1,000 pages.

AWS's IDP Accelerator sample now treats the two as interchangeable "Blueprint mode" back ends (`blueprint_service: textract-insights # or bedrock-data-automation (default)`) ([PR #2557](https://github.com/aws-solutions-library-samples/accelerated-intelligent-document-processing-on-aws/pull/2557)).

Not researched:

- OpenTofu coverage for Textract Insights
- EventBridge and Step Functions coverage
- us-east-1 availability (one third-party post says us-east-1 only; another says 18 Regions)
- Exam relevance

AIP-C01 names Bedrock Data Automation, so BDA stays the answer for this capstone. Because the output format is shared, a domain adapter written against `explainability_info` would port across.

## Open points for the first cloud-tier run

1. Do the actual `GetDataAutomationStatus` values match the API reference enum?
2. Does EventBridge `detail.job_id` equal the `invocationArn` suffix?
3. Is `explainability_info.geometry` present for documents with no extra project flag?
4. Can a newly created blueprint be referenced at `blueprint_stage = "LIVE"`?
5. Is a custom-output page billed $0.04 all-in?
6. What are the least-privilege S3 and KMS permissions for the caller?
