# NFIP Redacted Claims v3: bulk access and an Athena CTAS into Iceberg

Research for [#94](https://github.com/hslev/aip-c01-capstone/issues/94), a child of map [#91](https://github.com/hslev/aip-c01-capstone/issues/91). Researched 2026-12-23. Data profile: [`nfip-v3-iceberg-load.py`](nfip-v3-iceberg-load.py), a marimo notebook that runs DuckDB SQL read-only against a local copy of the Parquet export.

**Question.** How do we land NFIP Redacted Claims v3 as an Iceberg table that Athena can query, at almost no cost? The answer has to cover:

- the official bulk formats, sizes and refresh cadence;
- whether the local `.data/NfipClaimsV3.parquet` is the official export;
- a CTAS from raw Parquet into Iceberg: type mapping, partitioning, and the 100-partition limit;
- the Athena and S3 cost;
- the citation and attribution text, and what a committed sample may contain.

Scope: us-east-1, a $30/month budget, OpenTofu. Lake Formation is out of scope.

## TL;DR

- **Bulk files.** There are two full-file downloads and no JSON file:
  - Parquet: `https://www.fema.gov/about/reports-and-data/openfema/v3/NfipClaimsV3.parquet`, 107,977,813 bytes.
  - CSV: `https://www.fema.gov/about/reports-and-data/openfema/v3/NfipClaimsV3.csv`, 1,145,401,677 bytes.
  - Both have 2,731,064 records. The paged API is at `https://www.fema.gov/api/open/v3/NfipClaims`.
  - Cadence is `R/P1M` (monthly). The last data refresh was 2026-11-16, and both files carry `Last-Modified: Mon, 16 Nov 2026 23:00:00 GMT`.
- **The local file is the official export, byte for byte.** Its MD5 `baa19818ed64cdf2034fb7ae0c441876` equals the first part of the CDN ETag, and its byte size matches the server's `Content-Range`. It has **84 columns, not 89**, which matches the 84 fields in the OpenFEMA data dictionary. It was written by DuckDB v1.5.5 with ZSTD compression.
- **CTAS recipe.**
  1. Register the downloaded file as a Hive external Parquet table.
  2. Run **one** `CREATE TABLE ... WITH (table_type='ICEBERG', is_external=false, location=..., partitioning=ARRAY['yearOfLoss'])` that casts types.
  - 49 loss years (1978 to 2026) is under the 100-writer limit, so no `INSERT INTO` batching is needed.
  - `state × yearOfLoss` would be **2,648** partitions. That is over the limit, and each file would average about 40 KB, so it is rejected.
  - Partitioning by `state` alone (58) would also fit.
- **Type mapping.** Athena Iceberg does **not support `smallint`**, and 14 columns are int16, so cast them to `integer`. Its DDL only supports `timestamp` **without** time zone, so cast `asOfDate` (a UTC `timestamptz`) to `timestamp`. The decimals (`decimal(6,1)`, `(8,2)`, `(9,1)`, `(12,2)`) and the six `date32` columns map 1:1.
- **Cost.** Well under $0.10/month.
  - Storage: about 0.25 GB at $0.023/GB-month is about $0.006.
  - The CTAS scans about 108 MB, about $0.0005.
  - Each query is billed at least 10 MB ($0.00005). A full scan of every column costs about $0.0005.
  - Glue Data Catalog usage stays inside its free tier.
- **Attribution.**
  - Cite the endpoint with its version, plus the access date and preferably the time.
  - State "This product uses the Federal Emergency Management Agency's OpenFEMA API, but is not endorsed by FEMA. The Federal Government or FEMA cannot vouch for the data or analyses derived from these data after the data have been retrieved from the Agency's website(s)."
  - Don't use FEMA or DHS logos.
  - Don't modify the content and still present it as FEMA's.
  - Don't re-identify anyone.
- **Committed sample.** A small row subset with values unchanged and a provenance and disclaimer note next to it. Never the full file: at 102.98 MiB it is also over GitHub's 100 MiB per-file hard limit. `.data/` should be git-ignored.

## 1. Official bulk access

Sources: the [dataset page](https://www.fema.gov/openfema-data-page/nfip-redacted-claims-v3) and the dataset's metadata record from `https://www.fema.gov/api/open/v1/OpenFemaDataSets?$filter=name eq 'NfipClaims' and version eq 3`. Sizes come from `curl -r 0-0` (`Content-Range`). The server's `HEAD` reply sends no `Content-Length`.

| Distribution | URL | Records | Bytes | FEMA size band |
| --- | --- | --- | --- | --- |
| Parquet | `https://www.fema.gov/about/reports-and-data/openfema/v3/NfipClaimsV3.parquet` | 2,731,064 | 107,977,813 (~103 MiB) | "medium (50MB - 500MB)" (the metadata API says "500GB", a typo) |
| CSV | `https://www.fema.gov/about/reports-and-data/openfema/v3/NfipClaimsV3.csv` | 2,731,064 | 1,145,401,677 (~1.07 GiB) | "large (500MB - 10GB)" |
| API | `https://www.fema.gov/api/open/v3/NfipClaims` | paged | n/a | n/a |

The metadata record also gives the following:

- `accrualPeriodicity: R/P1M`, `lastDataSetRefresh: 2026-11-16T19:24:11Z`, `recordCount: 2731064`, `temporal: 1970-08-31/`, `license: null`.
- The page itself says the data "will be updated approximately monthly and will have a lag with the system of record".
- The [OpenFEMA FAQ](https://www.fema.gov/about/openfema/faq) says NFIP datasets are refreshed "every 30-60 days".

**Implication for ingest.** A monthly or manual re-download of the 108 MB Parquet file is the cheapest path. Ignore the CSV (10x larger) and the paged API (2.7 M rows). Data transferred into S3 from the internet is free ([S3 pricing](https://aws.amazon.com/s3/pricing/)). The ETag and `Last-Modified` headers are enough to detect a new release without downloading the file.

## 2. Is the local file the official export?

Yes. The evidence:

- **Byte size.** The local file is 107,977,813 bytes, and the server's `Content-Range` total is `/107977813`.
- **Checksum.** The local MD5 `baa19818ed64cdf2034fb7ae0c441876` equals the ETag prefix `"baa19818ed64cdf2034fb7ae0c441876:1794871797.223441"` (an Akamai-style MD5:timestamp ETag).
- **File metadata.** 2,731,064 rows, matching `recordCount`, in 23 row groups of 122,880 rows. `created_by = DuckDB version v1.5.5`, ZSTD.
- **Columns.** **84** columns. The ticket's "89" is wrong. The OpenFEMA `DataSetFields` dictionary for `NfipClaims` v3 has exactly 84 fields, and every name and type matches.
- **One dictionary mismatch.** The dictionary types `dateOfLoss` as `datetime`, but the Parquet file stores it as `date32`. `asOfDate` (`datetime` in the dictionary) is `timestamp[us, tz=UTC]`. The file is what Athena reads, so trust the file.

## 3. Profile relevant to partitioning

From the notebook (cells `cardinality`, `by_year`, `by_state`):

- **58 distinct `state` values.** These are the states plus DC, PR, VI, GU, AS and MP. There are also `UN` (16,441 rows) and a single blank `''` row. The data is very skewed: LA has 485,780 rows, FL 450,534 and TX 394,261, while MP has 5.
- **49 distinct `yearOfLoss` values, 1978 to 2026**, with no nulls. `yearOfLoss = year(dateOfLoss)` holds for every row. 2005 is the largest year with 277,027 rows; 2026 has 11,177 so far.
- **2,648 distinct `(state, yearOfLoss)` pairs.**
- `asOfDate` has a single value per export (`2026-11-16 00:00Z`): it is the snapshot date, not a per-row fact.

## 4. The CTAS into Iceberg

### 4a. Athena rules that shape the recipe

- **Table type.** Iceberg CTAS needs `table_type = 'ICEBERG'`. `is_external` "must be set to false". `location` is "Required for Iceberg tables", and `external_location` does not apply. `partitioned_by` and `bucketed_by` do not apply either; Iceberg uses `partitioning = ARRAY[...]` with transforms (`year`, `month`, `day`, `hour`, `bucket`, `truncate`, identity). The default format is Parquet ([CREATE TABLE AS](https://docs.aws.amazon.com/athena/latest/ug/create-table-as.html)).
- **Version and compression.** Athena creates Iceberg **v2** tables. On engine v3 the default Iceberg compression is **ZSTD** ([Create Iceberg tables](https://docs.aws.amazon.com/athena/latest/ug/querying-iceberg-creating-tables.html), [Iceberg compression](https://docs.aws.amazon.com/athena/latest/ug/compression-support-iceberg.html)).
- **The 100-partition limit.** "When you use CTAS to create a partitioned table, Athena has a write limit of 100 partitions" ([CTAS limitations](https://docs.aws.amazon.com/athena/latest/ug/ctas-considerations-limitations.html)). `INSERT INTO` has the same cap. The error is `HIVE_TOO_MANY_OPEN_PARTITIONS: Exceeded limit of 100 open writers for partitions/buckets`, and the documented workaround is one CTAS plus non-overlapping `INSERT INTO` batches of at most 100 partitions each ([workaround](https://docs.aws.amazon.com/athena/latest/ug/ctas-insert-into.html)).
  - The CTAS examples page says the cap counts **partition × bucket combinations** ("maximum of 100 unique bucket and partition combinations").
  - Iceberg tables hit the same cap, reported as `ICEBERG_TOO_MANY_OPEN_PARTITIONS` ([re:Post](https://repost.aws/questions/QUlMgUNkMpSVicSeEfR85WNQ/error-when-creating-iceberg-tables-with-hidden-partitions-using-athena-too-many-open-writers)). That is a lower-trust source, but it agrees with the AWS docs.
- **Ordering.** CTAS ignores `ORDER BY`, so you can't sort rows within a partition to get tighter min/max file statistics.

### 4b. Type mapping

Athena's [Iceberg data types](https://docs.aws.amazon.com/athena/latest/ug/querying-iceberg-supported-data-types.html) say `tinyint`, `smallint` and `char` are "Not supported for Iceberg tables in Athena". "Only Iceberg timestamp (without time zone) is supported for Athena Iceberg DDL statements like CREATE TABLE". `decimal(P,S)` and `date` map 1:1.

| Parquet (file) | Count | Raw Hive table declares | Iceberg CTAS selects |
| --- | --- | --- | --- |
| `int16` (INT32 + Int(16)) | 14 | `smallint` | `CAST(col AS integer)` (**required**) |
| `timestamp[us, tz=UTC]` (`asOfDate`) | 1 | `timestamp` | `CAST(asOfDate AS timestamp)` (the value is UTC midnight; record that the column is UTC) |
| `date32` | 6 | `date` | as is |
| `decimal128(6,1)`, `(8,2)`, `(9,1)`, `(12,2)` (INT32/INT64-backed) | 16 | `decimal(p,s)`, same p,s | as is (do **not** cast to `double`: money must stay exact) |
| `int32` / `int64` / `bool` / `string` | 12 / 2 / 11 / 22 | `int` / `bigint` / `boolean` / `string` | as is |

The 14 int16 columns are `basementEnclosureCrawlspaceType`, `policyCount`, `crsClassCode`, `locationOfContents`, `numberOfFloorsInTheInsuredBuilding`, `obstructionType`, `occupancyType`, `yearOfLoss`, `disasterAssistanceCoverageRequired`, `ficoNumber`, `floodCharacteristicsIndicator`, `floodWaterDuration`, `waterDepth` and `buildingDescriptionCode`.

Two points are **not verified against AWS docs**: whether the raw Hive table reads the INT32/INT64-backed decimals correctly, and how it reads the UTC-adjusted timestamp. Both should work in Athena engine v3 (Trino's Parquet reader), but the walking skeleton should check them with one `SELECT` comparing `sum(amountPaidOnBuildingClaim)` against DuckDB's value.

### 4c. Partitioning choice

| Option | Partitions | One CTAS? | Avg data per partition | Verdict |
| --- | --- | --- | --- | --- |
| none | 1 | yes | 108 MB | Fine on cost. Loses the "demonstrate partitioning" teaching value. |
| `yearOfLoss` (identity, after the cast to int) | 49 | **yes** | ~2.2 MB | **Recommended.** Time is the natural filter for portfolio trends. Grows by one partition a year. |
| `year(dateOfLoss)` (hidden) | 49 | yes | ~2.2 MB | Equivalent, but prunes only on `dateOfLoss` filters, not `yearOfLoss` ones. |
| `state` | 58 | yes | ~1.9 MB (heavily skewed) | Acceptable alternative. |
| `state, yearOfLoss` | 2,648 | no: CTAS + about 27 `INSERT INTO` batches | ~40 KB | **Rejected.** Over the limit, and tiny files. |
| `yearOfLoss, bucket(N, state)` | 49 × N | only if 49·N ≤ 100, so N ≤ 2 | | Not worth it. |

### 4d. Recipe

Steps:

1. Upload the file unchanged to `s3://<lake>/raw/nfip_claims_v3/snapshot=YYYY-MM-DD/NfipClaimsV3.parquet`.
2. Define the raw table over that prefix. The `aws_glue_catalog_table` resource in OpenTofu can do this with the Parquet SerDe, so no crawler is needed.
3. Run the CTAS:

```sql
CREATE TABLE portfolio.nfip_claims
WITH (
  table_type   = 'ICEBERG',
  is_external  = false,
  location     = 's3://<lake>/iceberg/nfip_claims/',
  format       = 'PARQUET',
  write_compression = 'ZSTD',
  partitioning = ARRAY['yearOfLoss']
) AS
SELECT
  id,
  CAST(asOfDate AS timestamp)                AS asOfDate,
  dateOfLoss,
  state,
  CAST(policyCount AS integer)               AS policyCount,
  -- ... every other column, CASTing the 14 smallint columns to integer ...
  amountPaidOnBuildingClaim,                 -- decimal(12,2) kept exact
  CAST(yearOfLoss AS integer)                AS yearOfLoss   -- partition column last
FROM portfolio_raw.nfip_claims_v3;
```

For the monthly refresh, take one of two routes:

- **(a) Replace the table.** `DROP TABLE` ("Because Iceberg tables are considered managed tables in Athena, dropping an Iceberg table also removes all the data in the table", per [Athena DROP TABLE for Iceberg](https://docs.aws.amazon.com/athena/latest/ug/querying-iceberg-drop-table.html)), then re-run the CTAS against the new snapshot. This is simplest, and costs about $0.0005 per run.
- **(b) Merge.** `MERGE INTO portfolio.nfip_claims t USING <new raw> s ON t.id = s.id ...`, then `OPTIMIZE` and `VACUUM`.

Route (a) fits a walking skeleton. Note that `DROP TABLE` and CTAS are SQL, not OpenTofu resources: OpenTofu owns the bucket, the Glue databases, the raw table and the workgroup, and a script or Lambda runs `StartQueryExecution`.

## 5. Cost (us-east-1)

Rates are from the AWS Price List API (`AmazonS3` and `AmazonAthena` offers for us-east-1), pulled on 2026-12-23:

- S3 Standard: $0.023 per GB-month (first 50 TB). PUT/COPY/POST/LIST: $0.005 per 1,000 requests. GET and other requests: $0.0004 per 1,000.
- Athena: $5.00 per TB scanned. [Athena pricing](https://aws.amazon.com/athena/pricing/) adds: "rounded up to the nearest megabyte, with a 10 MB minimum per query". DDL is free and failed queries aren't charged.
- Glue Data Catalog: the first 1 M objects and the first 1 M requests each month are free ([Glue pricing](https://aws.amazon.com/glue/pricing/)).

| Item | Estimate |
| --- | --- |
| Raw Parquet (0.108 GB) + Iceberg copy (~0.11 GB ZSTD) + one previous snapshot until VACUUM | ~0.3 GB × $0.023 = **~$0.007/month** |
| CTAS reading 108 MB | ~$0.0005 per run |
| Typical analytics query (a few columns, pruned) | billed at the 10 MB minimum = $0.00005 |
| 1,000 full-width scans a month (stress case) | 108 GB = $0.54 |
| PUTs from CTAS (~49-100 data files + metadata) | < $0.001 |
| Glue catalog (2 databases, 2 tables, a few hundred partitions/metadata objects) | $0 (free tier) |

The realistic total is **under $0.10/month**, a small fraction of the $30 budget. The one cost to watch is Athena query-result files left in the results bucket; set a lifecycle expiry on them.

## 6. Citation and attribution

From [OpenFEMA Terms and Conditions](https://www.fema.gov/about/openfema/terms-conditions):

- "Users should cite the specific API endpoint (including the version)". A dataset page URL may also be used.
- "Users should cite the date and preferably the time when the FEMA data are accessed, retrieved, or downloaded".
- Users must clearly state: **"This product uses the Federal Emergency Management Agency's OpenFEMA API, but is not endorsed by FEMA. The Federal Government or FEMA cannot vouch for the data or analyses derived from these data after the data have been retrieved from the Agency's website(s)."** (verbatim)
- "The logos and/or seals of FEMA and the Department of Homeland Security (DHS) may not be used" without prior written authorization.
- "You may not modify or falsely represent content accessed through FEMA's API". If you alter content, don't claim FEMA as its source.
- "you agree not to reidentify nor attempt to reidentify the individuals whose data is aggregated". The data "cannot be used to make determinations that might affect an individual's rights". On request, users must stop using the data and destroy copies.
- The terms page states no licence, and the metadata record has `license: null`. US federal works are generally not subject to copyright (17 U.S.C. § 105), but FEMA's terms above still apply as usage conditions.

FEMA's own example on the terms page follows the pattern "Federal Emergency Management Agency (FEMA), OpenFEMA Dataset: Disaster Declarations Summaries - v2. Retrieved from https://www.fema.gov/openfema-data-page/disaster-declarations-summaries-v2 on August 19, 2021, 12:34 PM EST. This product uses the FEMA OpenFEMA API, but is not endorsed by FEMA. The Federal Government or FEMA cannot vouch for the data or analyses derived from these data after the data have been retrieved from the Agency's website(s)."

Suggested citation line for the repo and UI, following that example:

> Federal Emergency Management Agency (FEMA), OpenFEMA Dataset: NFIP Redacted Claims - v3. Retrieved from https://www.fema.gov/openfema-data-page/nfip-redacted-claims-v3 (full-file Parquet export, data refresh 2026-11-16) on December 23, 2026, <time> UTC. This product uses the FEMA OpenFEMA API, but is not endorsed by FEMA. The Federal Government or FEMA cannot vouch for the data or analyses derived from these data after the data have been retrieved from the Agency's website(s).

Our cast copy (int16 to int, timestamptz to timestamp) is a derived representation. Label the Iceberg table as "derived from" OpenFEMA rather than "FEMA data", which keeps it clear of the "modify or falsely represent" clause.

## 7. What a committed sample may contain

- **Allowed:** a small, deterministic row subset, for example a few hundred rows across a handful of states and years, as a test fixture.
  - Values must be unchanged, with all 84 columns or a declared column subset.
  - Store it in Parquet or CSV next to a provenance note: the source URL, endpoint with version, data refresh date, download date and time, and the disclaimer above.
  - The data is already redacted. Latitude and longitude are 1-decimal; there are 337 distinct latitudes and 41,517 are null. `reportedCity` is "Currently Unavailable" in all rows. 55,827 rows have a blank ZIP code.
- **Not allowed:**
  - The full file. It's against repo hygiene, and at 107,977,813 bytes (102.98 MiB) GitHub rejects it outright.
  - Any enrichment that joins the rows to other data to pin down properties or people (the re-identification clause).
  - FEMA or DHS logos.
- **Do now:** add `.data/` to the root `.gitignore`. It is not ignored today, so one `git add -A` would stage a 103 MiB file.

## Sources

- FEMA, [NFIP Redacted Claims v3 dataset page](https://www.fema.gov/openfema-data-page/nfip-redacted-claims-v3)
- FEMA, OpenFEMA metadata API: `https://www.fema.gov/api/open/v1/OpenFemaDataSets` and `.../v1/DataSetFields` (queried 2026-12-23)
- FEMA, [OpenFEMA Terms and Conditions](https://www.fema.gov/about/openfema/terms-conditions) and [OpenFEMA FAQ](https://www.fema.gov/about/openfema/faq)
- AWS, Athena: [CREATE TABLE AS](https://docs.aws.amazon.com/athena/latest/ug/create-table-as.html), [CTAS limitations](https://docs.aws.amazon.com/athena/latest/ug/ctas-considerations-limitations.html), [100-partition workaround](https://docs.aws.amazon.com/athena/latest/ug/ctas-insert-into.html), [CTAS examples](https://docs.aws.amazon.com/athena/latest/ug/ctas-examples.html), [Create Iceberg tables](https://docs.aws.amazon.com/athena/latest/ug/querying-iceberg-creating-tables.html), [Iceberg data types](https://docs.aws.amazon.com/athena/latest/ug/querying-iceberg-supported-data-types.html), [Iceberg compression](https://docs.aws.amazon.com/athena/latest/ug/compression-support-iceberg.html)
- AWS, [Athena pricing](https://aws.amazon.com/athena/pricing/), [S3 pricing](https://aws.amazon.com/s3/pricing/), [Glue pricing](https://aws.amazon.com/glue/pricing/), and the AWS Price List API offer files for `AmazonS3` and `AmazonAthena` in us-east-1
- AWS re:Post, [ICEBERG_TOO_MANY_OPEN_PARTITIONS on Iceberg CTAS](https://repost.aws/questions/QUlMgUNkMpSVicSeEfR85WNQ/error-when-creating-iceberg-tables-with-hidden-partitions-using-athena-too-many-open-writers) (lower trust, corroborating)
- Local measurement: [`nfip-v3-iceberg-load.py`](nfip-v3-iceberg-load.py) (marimo + DuckDB, read-only)
