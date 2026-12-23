# /// script
# requires-python = ">=3.12"
# dependencies = ["marimo", "duckdb", "polars", "pyarrow"]
# ///
"""Read-only profile of the OpenFEMA NFIP Redacted Claims v3 Parquet export.

Backs research/nfip-v3-iceberg-load.md. The data file is never committed; point
NFIP_PARQUET at a local copy of
https://www.fema.gov/about/reports-and-data/openfema/v3/NfipClaimsV3.parquet

    uv run --no-project --with marimo --with duckdb --with polars --with pyarrow \
        marimo edit research/nfip-v3-iceberg-load.py
    # or headless:
    NFIP_PARQUET=/abs/path/NfipClaimsV3.parquet uv run --no-project \
        --with marimo --with duckdb --with polars --with pyarrow \
        python research/nfip-v3-iceberg-load.py
"""

import marimo

__generated_with = "0.10.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import os

    import duckdb
    import marimo as mo

    path = os.environ.get("NFIP_PARQUET", ".data/NfipClaimsV3.parquet")
    # In-memory DuckDB; the Parquet file is only ever read.
    con = duckdb.connect(":memory:")
    return con, mo, path


@app.cell
def _(con, mo, path):
    file_meta = mo.sql(
        f"""
        SELECT num_rows, num_row_groups, created_by, format_version
        FROM parquet_file_metadata('{path}')
        """,
        engine=con,
    )
    return (file_meta,)


@app.cell
def _(con, mo, path):
    # Physical and logical Parquet types per column: decimals are INT32/INT64-backed,
    # asOfDate is a UTC-adjusted microsecond timestamp, int16 columns are INT32 + Int(16).
    schema = mo.sql(
        f"""
        SELECT name, type AS physical_type, logical_type, converted_type
        FROM parquet_schema('{path}')
        WHERE name <> 'duckdb_schema'
        """,
        engine=con,
    )
    return (schema,)


@app.cell
def _(con, mo, path):
    # Columns grouped by DuckDB type: tells us what needs a CAST for Athena Iceberg
    # (SMALLINT is unsupported; TIMESTAMP WITH TIME ZONE is unsupported in DDL).
    types = mo.sql(
        f"""
        SELECT column_type, count(*) AS n, string_agg(column_name, ', ') AS columns
        FROM (DESCRIBE SELECT * FROM read_parquet('{path}'))
        GROUP BY column_type
        ORDER BY n DESC
        """,
        engine=con,
    )
    return (types,)


@app.cell
def _(con, mo, path):
    cardinality = mo.sql(
        f"""
        SELECT
            count(*)                                   AS rows,
            count(DISTINCT state)                      AS states,
            count(DISTINCT yearOfLoss)                 AS years,
            min(yearOfLoss)                            AS min_year,
            max(yearOfLoss)                            AS max_year,
            count(DISTINCT (state, yearOfLoss))        AS state_year_combos,
            count(*) FILTER (yearOfLoss <> year(dateOfLoss)) AS year_mismatch,
            count(DISTINCT asOfDate)                   AS as_of_dates,
            max(asOfDate)                              AS as_of,
            min(dateOfLoss)                            AS first_loss,
            max(dateOfLoss)                            AS last_loss
        FROM read_parquet('{path}')
        """,
        engine=con,
    )
    return (cardinality,)


@app.cell
def _(con, mo, path):
    by_year = mo.sql(
        f"""
        SELECT yearOfLoss, count(*) AS claims
        FROM read_parquet('{path}')
        GROUP BY ALL ORDER BY yearOfLoss
        """,
        engine=con,
    )
    return (by_year,)


@app.cell
def _(con, mo, path):
    by_state = mo.sql(
        f"""
        SELECT state, count(*) AS claims
        FROM read_parquet('{path}')
        GROUP BY ALL ORDER BY claims DESC
        """,
        engine=con,
    )
    return (by_state,)


@app.cell
def _(con, mo, path):
    # Redaction granularity, relevant to what a committed sample may contain.
    redaction = mo.sql(
        f"""
        SELECT
            count(*) FILTER (latitude IS NULL)                    AS lat_null,
            count(DISTINCT latitude)                              AS distinct_lat_1dp,
            count(*) FILTER (reportedZipCode = '')                AS zip_blank,
            count(*) FILTER (reportedCity = 'Currently Unavailable') AS city_unavailable,
            count(*) FILTER (censusGeoid IS NULL)                 AS geoid_null
        FROM read_parquet('{path}')
        """,
        engine=con,
    )
    return (redaction,)


if __name__ == "__main__":
    app.run()
