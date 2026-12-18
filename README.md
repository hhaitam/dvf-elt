# DVF ELT Pipeline

[![CI](https://github.com/hhaitam/dvf-elt/actions/workflows/ci.yml/badge.svg)](https://github.com/hhaitam/dvf-elt/actions/workflows/ci.yml)

A batch ELT pipeline that ingests French public real-estate transaction data (DVF —
Demandes de Valeurs Foncières) and produces price statistics per commune and year.

Built as a portfolio project to practice real data engineering patterns: idempotent
loads, data quality checks, a layered (bronze/silver/gold) warehouse, and pipeline
orchestration with failure tracking.

## What it does

1. **Ingest** — downloads the yearly DVF file from data.gouv.fr as a stream and
   records its URL, size and SHA-256 in a manifest.
2. **Bronze** — parses the CSV and loads the six columns the pipeline uses into
   Postgres. Rows that cannot be parsed go to a quarantine file.
3. **Silver** — deduplicates, filters out rows without a price, and computes price
   per square meter.
4. **Gold** — aggregates silver into per-commune, per-year statistics: transaction
   count, average/median/min/max price per m².
5. **Enrichment** — fetches population, département and région for each commune from
   the French government geo API into `commune_reference`, ready to join with gold.

The gold table was also exported to Parquet, stored in S3 and loaded into Snowflake.
Those steps are run by hand (see [Known limitations](#known-limitations)).

Bronze, silver and gold are idempotent: re-running the pipeline on the same source
file never duplicates data. Every run is recorded in `pipeline_executions`, with
per-stage status, so a failure at any step is traceable after the fact.

## Architecture

```mermaid
flowchart LR
    DVF[data.gouv.fr<br/>DVF CSV] -->|download + SHA-256| RAW[Local file<br/>+ manifest]

    subgraph PIPE[Orchestrated pipeline, Postgres]
        BRONZE[(bronze)] --> SILVER[(silver)] --> GOLD[(gold)] --> REF[(commune_reference)]
    end

    RAW --> BRONZE
    RAW -.->|unparsable rows| QUAR[Quarantine file]
    GEO[geo.api.gouv.fr] --> REF

    GOLD -.->|manual| PARQUET[Parquet] -.->|manual| S3[(AWS S3)] -.->|manual COPY INTO| SNOW[(Snowflake)]
```

Solid arrows are automated; dotted arrows to Parquet, S3 and Snowflake are manual steps.

Design decision: [why Postgres before Snowflake](docs/adr/0001-postgres-before-snowflake.md).

## Tech stack

- Python (ingestion, orchestration, data access)
- PostgreSQL 16, running in Docker
- pytest (unit tests with mocked HTTP, integration tests against a real database)
- GitHub Actions (CI: lint, unit tests and integration tests on every pull request)
- AWS S3 (storage), IAM (least-privilege access)
- Snowflake (cloud data warehouse, loaded through an S3 storage integration)

## How to run it

Prerequisites: Docker, Python 3.11+.

```bash
git clone https://github.com/hhaitam/dvf-elt.git
cd dvf-elt
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# start Postgres and create the tables
docker compose -f docker/docker-compose.yml up -d
until docker exec dvf_postgres pg_isready -h 127.0.0.1 -U dvf_user -d dvf; do sleep 1; done
for t in bronze_dvf silver_dvf gold_dvf pipeline_runs pipeline_executions commune_reference; do
  docker exec -i dvf_postgres psql -U dvf_user -d dvf < sql/$t.sql
done

# download the DVF file (about 100 MB), then run the pipeline
python -m dvf_elt.ingest.run_ingest
python -m dvf_elt.run_pipeline_cli
```

The database connection can be changed with the `DVF_CONN_STR` environment variable.

## Running the tests

```bash
pytest -v -m "not integration"   # fast, no database needed
pytest -v -m integration         # needs the Postgres container running
```

Integration tests load a 5,000-row sample (`tests/fixtures/`) into a separate
`dvf_test` database, which is recreated on each run. They never touch the `dvf` database.

## What the tests verify

- Loading the same file twice does not duplicate rows (`tests/test_load_bronze.py`).
- Gold transaction counts reconcile exactly with silver (`tests/test_gold.py`).
- Silver passes the data quality checks: no zero prices, no nulls in required
  columns, a minimum row count (`tests/test_checks.py`).
- A successful run records every stage; a missing source file fails at bronze; a
  crash at silver is recorded and gold is never attempted (`tests/test_pipeline.py`).
- The geo API client retries on timeouts and gives up cleanly (`tests/test_geo_api.py`).

CI runs all of these on every pull request, against a disposable Postgres 16.

## Known limitations

- **Price per m² can be wrong for sales covering several properties.** DVF repeats the
  full sale price on each property's row, and the pipeline divides it by that row's
  surface only. Grouping by `id_mutation` is the next fix.
- The quality checks run in the tests, not yet as a pipeline stage.
- The SHA-256 is recorded but not compared with a reference, so it does not detect a
  corrupted download.
- One year per run, loaded in full: no multi-year or incremental loading yet.
- No scheduler: the pipeline is started by hand.
- The Parquet export, S3 upload and Snowflake load are manual. The export also needs
  `pandas` and `pyarrow`, which are not in the project dependencies yet.
- No dbt yet: transformations are plain SQL.

## Project structure

```
dvf-elt/
├── src/dvf_elt/
│   ├── ingest/               # download, manifest, parsing, geo API client
│   ├── load/                 # bronze/silver/gold loaders, commune enrichment
│   ├── quality/              # data quality checks
│   ├── export/               # gold to Parquet
│   ├── config.py             # source URL, database connection
│   ├── pipeline.py           # runs bronze -> silver -> gold -> enrichment
│   └── run_pipeline_cli.py   # command-line entry point
├── sql/                      # table definitions, transformations, Snowflake setup
├── tests/                    # unit tests (mocked) + integration tests (real DB)
├── docker/                   # Postgres via docker compose
├── docs/adr/                 # design decisions
└── .github/workflows/        # CI
```
