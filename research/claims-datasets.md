# Public and synthetic claims datasets

Research for [#4](https://github.com/hslev/aws-learning-journey/issues/4) (child of map #1). Researched 2026-12-16.

**Question.** Which public datasets exist for insurance claims processing, covering both unstructured claim documents (forms, invoices, photos, adjuster notes) and structured claims tables, with licences that allow a public portfolio repo? If none are good enough, what is a credible way to generate synthetic claim documents and tables, including realistic PII for redaction practice?

## TL;DR

- **No public dataset contains real, unstructured claim files** (FNOL forms, adjuster notes, repair invoices and photos for the same claim) under a licence that allows redistribution. Real claim files are full of PII, and insurers don't publish them. You'll have to synthesise the document side for every line of business.
- **Structured data is good for health and property, weak for auto, and almost absent for travel:**
  - **Health:** CMS synthetic Medicare claims. The CMS user guide says they "can be released publicly without restrictions". Synthea is Apache-2.0.
  - **Property:** FEMA NFIP Redacted Claims v3, about 2.7 M real flood claims. FEMA's terms require an attribution statement.
  - **Auto:** freMTPL2 (GPL-2+ at its source) and a Kaggle fraud CSV with unclear provenance.
  - **Travel:** nothing usable.
- **Recommendation:** build one synthetic generator, `claimgen`, and anchor its distributions to the public tables:
  - The generator writes a canonical claim record and seeds the PII with Faker.
  - An LLM writes the narrative documents: FNOL statement, adjuster notes, emails.
  - HTML/Typst templates render the documents to PDF, and Augraphy optionally adds scan noise.
  - Ground-truth JSON comes from the same seed as the documents, so the extraction eval gets labels for free.

## 1. Public datasets: inventory

Legend for the "Public repo?" column:

- **OK**: you may commit the data or a sample of it.
- **Link-only**: reference it and download it in a script, but don't commit it.
- **No**: NC/research-only terms or unclear rights.

### 1a. Structured claims tables

| Line | Dataset | What it is | Licence / terms (primary source) | Public repo? |
|---|---|---|---|---|
| Health | **CMS Synthetic Medicare Enrollment, FFS Claims & PDE** ([data.cms.gov](https://data.cms.gov/collection/synthetic-medicare-enrollment-fee-for-service-claims-and-prescription-drug-event)) | 8,671 synthetic beneficiaries. Carrier, inpatient, outpatient, DME, HHA, hospice, SNF and Part D files in CMS RIF CSV layout. Generated with Synthea. | The [user guide (May 2023)](https://data.cms.gov/sites/default/files/2023-05/d51e1218-68c3-4c7c-9598-0b81f22fe903/User%20Guide%20-%20CMS%20Synthetic%20RIF%20Files%20May%202023_AM508_v2.pdf) says: "the typical privacy and security restrictions do not apply, and the data can be released publicly without restrictions". Real data "was not used to train or construct" it. | **OK** |
| Health | **Synthea** ([site](https://synthetichealth.github.io/synthea/), [repo](https://github.com/synthetichealth/synthea)) | Patient simulator. CSV export includes `claims`, `claims_transactions`, `payers` and `payer_transitions` ([data dictionary](https://github.com/synthetichealth/synthea/wiki/CSV-File-Data-Dictionary)). FHIR export includes `Coverage` and `ExplanationOfBenefit` ([claims wiki](https://github.com/synthetichealth/synthea/wiki/Claims,-Payers,-and-Insurance)). | Apache-2.0 (repo LICENSE) | **OK** (run it yourself; output is yours) |
| Health | CMS DE-SynPUF 2008–2010 ([cms.gov](https://www.cms.gov/data-research/statistics-trends-and-reports/medicare-claims-synthetic-public-use-files)) | Older synthetic Medicare claims PUF. | Free download, subject to the CMS public-use data disclaimer. CMS says it has "very limited inferential research value". | OK, but superseded by the row above |
| Property | **FEMA NFIP Redacted Claims v3** ([dataset page](https://www.fema.gov/openfema-data-page/nfip-redacted-claims-v3)) | 2,731,064 real flood-claim transactions with PII redacted. Fields include `dateOfLoss`, `causeOfDamage`, `waterDepth`, `amountPaidOnBuildingClaim`/`Contents`, coverage, flood zone, state/county, and lat/long rounded to 1 decimal place. CSV, Parquet or API, refreshed monthly. v2 (`FimaNfipClaims`) is deprecated (frozen 2026-06-01, removal 2026-10-15). | [OpenFEMA T&C](https://www.fema.gov/about/openfema/terms-conditions): no re-identification. You must cite the endpoint and version plus the access date, and include the statement *"This product uses the Federal Emergency Management Agency's OpenFEMA API, but is not endorsed by FEMA."* No FEMA logos. The terms don't explicitly grant redistribution. | **OK as a sample + fetch script.** Commit a small extract with the citation; pull the bulk at build time. |
| Auto | **freMTPL2freq / freMTPL2sev** ([OpenML 41214](https://www.openml.org/search?type=data&id=41214)) | 677,991 French motor third-party liability policies with claim counts, plus a claim-severity table. Real actuarial data. | OpenML labels it **CC0**, but the upstream [CASdatasets](https://github.com/dutangc/CASdatasets) package is **GPL (>= 2)**. The licences conflict, so trust the upstream one. | **Link-only.** Use it to calibrate frequency and severity distributions. Don't commit it. |
| Auto | Kaggle "Vehicle Insurance Claim Fraud Detection" (`fraud_oracle.csv`, [Kaggle](https://www.kaggle.com/datasets/shivamb/vehicle-claim-fraud-detection)) | 15,420 claims × 33 columns, about 6% labelled as fraud. | The Kaggle page says CC0, but the file is reportedly Angoss/Oracle sample data, so provenance is unverified. (Kaggle pages are JS-rendered, so I couldn't fetch the licence directly; it comes from search listings.) | **No** to committing; schema inspiration only |
| Travel | Kaggle "Travel Insurance" ([mhdzahier](https://www.kaggle.com/datasets/mhdzahier/travel-insurance)) | Policy-level table with a binary claim flag; no claim detail. | ODbL for the database, but "Contents: © Original Authors"; origin unknown. | **No** |
| Any | Assorted "insurance claims" Kaggle CSVs (MIT/CC0/Apache labels) | Mostly student-made or synthetic, with no documented provenance. | The licence labels are self-declared by uploaders. | Don't bother; your own generator is more credible |

### 1b. Unstructured documents and images

| Line | Dataset | What it is | Licence / terms | Public repo? |
|---|---|---|---|---|
| Health | **AWS guidance sample CMS-1500 claims** ([repo](https://github.com/aws-solutions-library-samples/guidance-for-multimodal-data-processing-using-amazon-bedrock-data-automation), `assets/data/claims_review/cms_1500/sample{1,2,3}_cms-1500-P.pdf`, plus 3 Evidence-of-Coverage PDFs and a homeowner application) | Three filled synthetic professional-claim forms, built for Bedrock Data Automation blueprints. | **MIT-0** (checked via the GitHub API) | **OK**. Useful seed and template references, but only three docs. |
| Auto | AWS `sample-multimodal-claims-processing-recommendation-system` ([repo](https://github.com/aws-samples/sample-multimodal-claims-processing-recommendation-system)) | Serverless auto-claims demo with a sample claim PDF and sample policies. | **MIT-0** | OK (tiny) |
| Multi | AWS `sample-claimflow-devops-agent-workshop` ([repo](https://github.com/aws-samples/sample-claimflow-devops-agent-workshop)) | Health, motor, property and travel claims app (Fargate, Aurora, Bedrock, Textract). Useful as a schema and domain reference. | **MIT-0** | OK for reference |
| Auto photos | **CarDD** ([site](https://cardd-ustc.github.io/)) | 4,000 car-damage images, 9,000+ instances, 6 classes. | Gated behind a licensing form; terms aren't published. | **No** |
| Auto photos | Roboflow Universe car-damage sets, e.g. [car-damage-images (kadad)](https://universe.roboflow.com/car-damage-kadad/car-damage-images), about 300–2,300 images | Small detection and segmentation sets. | Listed as CC BY 4.0, but these are community uploads, often scraped, so the rights to the underlying photos are unverified. (Roboflow returned 403 to direct fetch; the licence comes from search listings.) | **Link-only, with caution** |
| Property photos | **xBD / xView2** ([xview2.org](https://xview2.org/dataset)) | Satellite pre/post-disaster building damage, 850k building polygons. | **CC BY-NC-SA 4.0** | **No** (NC, and satellite imagery doesn't look like claim photos anyway) |
| Generic forms | **FUNSD** ([site](https://guillaumejaume.github.io/FUNSD/), [terms](https://guillaumejaume.github.io/FUNSD/work/)) | 199 annotated noisy scanned forms taken from RVL-CDIP. | "Non-commercial, research and educational purposes" only. Image copyright belongs to RVL-CDIP sources. | **No** |
| Receipts/invoices | **CORD** ([repo](https://github.com/clovaai/cord)) | 1,000 annotated Indonesian receipts per version. | **CC BY 4.0** | OK. The only clean-licence real-receipt set, but restaurant receipts aren't repair invoices. Marginal value. |
| Adjuster notes / FNOL narratives | — | **None found.** | — | — |

**Finding:** no public source gives you a *claim file*: several linked documents (form, invoice, photos, notes) belonging to one claim, with ground truth. That linkage is exactly what the capstone needs for extraction, human-in-the-loop review and agents, so you'll have to generate it.

## 2. Synthetic generation approaches

| Approach | Tooling (licence) | Strength | Weakness |
|---|---|---|---|
| **Simulator for health** | Synthea (Apache-2.0) | Coherent patients, encounters, claims, EOBs and payers. Coded (SNOMED, CVX). CMS itself uses it. | US-Medicare-centric. Line-item distributions diverge from real claims, and each diagnosis gets one code (CMS guide §4). Produces no PDFs or images. |
| **Faker-seeded PII** | [Faker](https://github.com/joke2k/faker) (MIT, v40.x) | Names, addresses, phone numbers, emails, IBANs, dates. Locale-aware. The `automotive` provider has `license_plate()` and `vin()` with a valid check digit. Deterministic via `seed()`. | Values are uncorrelated with each other, so you'll need your own glue for consistency. |
| **PII-labelled text for redaction evals** | [presidio-research](https://github.com/microsoft/presidio-research) (MIT). `presidio_evaluator/data_generator/faker_extensions` fills templates with Faker values and emits BIO tags and spans. | Ground-truth PII spans for free, which is exactly what a Comprehend/Guardrails PII-redaction eval needs. | Its bundled name list comes from Fake Name Generator (CC BY-SA 3.0 US), so if you commit generated data, use plain Faker providers instead. |
| **LLM-written narratives** | Bedrock model (Claude or Nova) given a structured claim record and Faker PII; outputs an FNOL statement, adjuster notes, claimant email, repair estimate line items | Realistic, varied prose. Can inject controlled defects (missing policy number, date conflicts, fraud signals) as labelled test cases. | Hallucination drift away from the seed record. Mitigate by generating *from* the record and validating back against it. Costs pennies at this scale. |
| **Render to PDF/image** | HTML+CSS to PDF via [WeasyPrint](https://github.com/Kozea/WeasyPrint) (BSD-3), or [Typst](https://github.com/typst/typst) (Apache-2.0); [Augraphy](https://github.com/sparkfish/augraphy) (MIT) for scan, fax and photocopy noise | Pixel-real documents for Textract and Bedrock Data Automation. Ground truth equals the seed JSON. | Template variety is limited. Use 3–5 layouts per document type. |
| **Damage photos** | (a) Image model such as Amazon Nova Canvas, prompted from the claim record; (b) a handful of link-only CC BY images; (c) none: describe the photos in text | (a) Fully owned and committable, matched to the claim. | Check the model's output terms before committing. Image realism doesn't matter for the exam, which is about multimodal *pipelines*, not CV accuracy. |
| **Distribution anchoring** | Fit simple marginals (claim amount, cause, delay to report) from NFIP, freMTPL2 or CMS, and sample from them | Makes aggregate dashboards look plausible and gives the governed query agent believable numbers. | Only marginal distributions, not joint ones. That's fine for a portfolio project. |

## 3. Recommended strategy per line

| Line | Structured table | Documents | Verdict |
|---|---|---|---|
| **Health** | CMS synthetic RIF claims (commit freely) or your own Synthea run | Render CMS-1500-style forms and itemised invoices from Synthea claims. The three AWS MIT-0 CMS-1500 samples serve as layout references and smoke tests. | **Most credible line.** Real-format, government-blessed synthetic data plus a public standard form. Note that health data adds HIPAA-flavoured PII/PHI redaction, which maps to Comprehend Medical / Guardrails. |
| **Property** | FEMA NFIP v3 sample, committed with the OpenFEMA citation; bulk pulled via a script | LLM-generated FNOL, adjuster notes and contractor estimates rendered to PDF, seeded from NFIP rows (cause, depth, amounts) plus Faker PII | **Strong.** Real claim economics plus synthetic documents. Flood only, but that's a coherent bounded domain. |
| **Auto** | Synthetic, with frequency and severity calibrated from freMTPL2 (link-only) | LLM-generated FNOL, police-report-style narrative and body-shop invoice; Faker VIN and plate; optional generated or link-only damage photos | **Workable, but fully synthetic.** Most recognisable to readers; no clean real data. |
| **Travel** | Fully synthetic | Fully synthetic (receipts, medical bills abroad, delay certificates) | **Weakest.** No public anchor data at all. Skip unless the domain model needs it. |

**Overall recommendation for the capstone:**

1. Pick one or two lines, not four. **Health** (best data provenance) or **property** (real NFIP numbers behind the dashboards) are the strongest choices. Auto is the most "classic" demo but is all synthetic.
2. Build a single `claimgen` package (uv, deterministic seed) that emits, per claim:
   - a canonical JSON claim record (the ground truth)
   - 2–4 rendered PDFs or images
   - PII span labels
   - optionally, defect and fraud labels

   This one artefact feeds the extraction-accuracy eval, the PII-redaction eval, human-in-the-loop review queues and the claims DB that the governed query agent runs over.
3. Commit generated data and the generator. For third-party tables, commit only small extracts where the terms clearly allow it (CMS synthetic, NFIP with citation). Everything else gets a download script.
4. Put a `DATA_SOURCES.md`/licence note in the repo with the OpenFEMA attribution statement and dataset versions and access dates. That attribution is mandatory per the FEMA T&C.

## Open questions / caveats

- I couldn't verify Kaggle and Roboflow licence fields from the primary pages (JS-rendered or 403). They come from search-result listings, so treat them as unverified.
- The freMTPL2 licence conflict (CC0 on OpenML vs GPL-2+ upstream) isn't resolved here. Avoid redistributing it.
- I didn't check Amazon Nova Canvas or other image-model output-ownership terms. Check them before committing generated photos.
- The OpenFEMA terms say data may be used "solely for statistical research or as a reporting record". A portfolio demo using the data for analytics is consistent with that, but it isn't explicitly addressed.
