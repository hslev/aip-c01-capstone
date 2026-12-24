# Data sources

Every outside dataset this repo uses, how to cite it, and where the copies are. The repo's [MIT license](LICENSE) covers our code, not this data.

## NFIP Redacted Claims, v3 (FEMA)

Historical flood insurance claims, already redacted by FEMA. Portfolio Analytics reads them as historical Loss Records.

- **Dataset page:** <https://www.fema.gov/openfema-data-page/nfip-redacted-claims-v3>
- **API endpoint and version:** <https://www.fema.gov/api/open/v3/NfipClaims>
- **File we use:** the full Parquet export, <https://www.fema.gov/about/reports-and-data/openfema/v3/NfipClaimsV3.parquet>
- **Data refresh:** 2026-11-16
- **Retrieved:** December 23, 2026, 10:10 UTC
- **Size:** 107,977,813 bytes
- **SHA-256:** `96a3e607e9d649811c7a863715af76a72bdb456c0372a9fa138be0d6cba6f43e`
- **MD5:** `baa19818ed64cdf2034fb7ae0c441876`

### Citation

> Federal Emergency Management Agency (FEMA), OpenFEMA Dataset: NFIP Redacted Claims - v3. Retrieved from https://www.fema.gov/openfema-data-page/nfip-redacted-claims-v3 on December 23, 2026, 10:10 UTC. This product uses the FEMA OpenFEMA API, but is not endorsed by FEMA. The Federal Government or FEMA cannot vouch for the data or analyses derived from these data after the data have been retrieved from the Agency's website(s).

### Disclaimer

> This product uses the Federal Emergency Management Agency's OpenFEMA API, but is not endorsed by FEMA. The Federal Government or FEMA cannot vouch for the data or analyses derived from these data after the data have been retrieved from the Agency's website(s).

### Copies

The full export is never committed, not even through Git LFS: FEMA can ask for every copy to be destroyed, and a copy in a public repo can't be recalled. The repo holds only its pin ([nfip_pin.json](backend/portfolio-analytics/admin/src/portfolio_analytics_admin/nfip_pin.json): URL, size and checksums). The raw snapshot is the lasting copy, because FEMA serves only the latest refresh.

| Copy | Where | Changed? |
| --- | --- | --- |
| The pinned export | `.data/NfipClaimsV3.parquet` on a developer's machine, git-ignored; `mise run nfip:fetch` puts it there | No, byte for byte |
| Sample for tests | `backend/portfolio-analytics/admin/tests/data/nfip_sample.parquet`: 1,000 rows, chosen by `ORDER BY md5(id)` | Fewer rows; every column and value as published |
| Golden Set anchors | `backend/tooling/evals/golden/proof-of-loss/anchors.json`: 34 losses since April 2021, drawn by state with a fixed seed | Derived from OpenFEMA: fewer rows, and only 14 columns |
| Golden Set documents | `backend/tooling/evals/golden/proof-of-loss/pol-*/`: 36 synthetic Proofs of Loss and their Source Records | Derived from OpenFEMA: the date, state, ZIP, coverage and deductible of an anchor, amounts worked out from its damage, and invented people, streets and cities |
| Raw snapshots | The private lake bucket in S3, under `raw/nfip_claims_v3/snapshot=<refresh date>/`; one per refresh, never deleted | No, byte for byte |
| Athena table | `portfolio.nfip_loss_records`, an Iceberg table in the same bucket | Derived from OpenFEMA: 14 small-integer columns are stored as `integer`, and `asOfDate` as a UTC `timestamp` without a time zone |

### Rules

From [OpenFEMA's terms and conditions](https://www.fema.gov/about/openfema/terms-conditions):

- Keep the citation and disclaimer next to every copy, and wherever results from this data are published.
- Use the data only for statistical research or as a reporting record.
- Never use FEMA or DHS logos or seals.
- Never try to identify the people or properties behind the records, never join the data to anything that could, and never publish facts that may lead to a person being identified.
- Never present changed data as FEMA's; call it "derived from OpenFEMA".
- Never use the data to decide anything about a person's rights or benefits.
- If FEMA asks, stop using the data and destroy every copy in the table above, including each developer's `.data/`. The lake bucket's policy denies deleting raw snapshots, so change that first.

Compared with FEMA's page (last updated January 22, 2025) on December 24, 2026: the disclaimer is word for word, and the citation follows FEMA's example.

### Moving to a newer refresh

FEMA replaces the file about once a month, at the same URL. [DEVS.md](DEVS.md#the-nfip-data) has the steps. In the same PR, update the refresh date, the retrieval time, the size and the checksums above.

## FEMA Proof of Loss form

FEMA Form FF-206-FY-21-108, "Proof of Loss – Building & Contents (Policyholder-Prepared)", and its predecessor 086-0-09. They are the models for our synthetic Proofs of Loss; no copy of either is in this repo.

- **Source:** <https://www.fema.gov/flood-insurance/find-form/policyholders>
- **Copyright:** none. The form is a work of the United States Government (17 U.S.C. § 105).
- **Rule:** our documents are stamped as synthetic specimens and carry no FEMA or DHS logo or seal.
