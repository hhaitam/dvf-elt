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
2. **Bronze** — parses the CSV and loads the columns the pipeline uses into
   Postgres. Rows that cannot be parsed go to a quarantine file.
3. **Silver** — builds one row per sale, filters out sales without a price, and
   computes price per square meter (see [below](#one-row-per-sale)).
4. **Quality checks** — stop the run before gold if silver has zero prices, missing
   required values, too few rows, or an implausible median price per m².
5. **Gold** — aggregates silver into per-commune, per-year statistics: transaction
   count, average/median/min/max price per m².
6. **Enrichment** — fetches population, département and région for each commune from
   the French government geo API into `commune_reference`, ready to join with gold.

The gold table was also exported to Parquet, stored in S3 and loaded into Snowflake.
Those steps are run by hand (see [Known limitations](#known-limitations)).

A [Power BI dashboard](#dashboard) reads the silver table through a small export script.

Bronze, silver and gold are idempotent: re-running the pipeline on the same source
file never duplicates data. Every run is recorded in `pipeline_executions`, with
per-stage status, so a failure at any step is traceable after the fact.

## Architecture

```mermaid
flowchart LR
    DVF[data.gouv.fr<br/>DVF CSV] -->|download + SHA-256| RAW[Local file<br/>+ manifest]

    subgraph PIPE[Orchestrated pipeline, Postgres]
        BRONZE[(bronze)] --> SILVER[(silver)] --> CHECKS{quality<br/>checks} -->|pass| GOLD[(gold)] --> REF[(commune_reference)]
    end

    RAW --> BRONZE
    RAW -.->|unparsable rows| QUAR[Quarantine file]
    GEO[geo.api.gouv.fr] --> REF

    SILVER -.->|manual export| BI[Power BI dashboard]
    GOLD -.->|manual| PARQUET[Parquet] -.->|manual| S3[(AWS S3)] -.->|manual COPY INTO| SNOW[(Snowflake)]
```

Solid arrows are automated; dotted arrows to Parquet, S3, Snowflake and Power BI are manual steps.

Design decision: [why Postgres before Snowflake](docs/adr/0001-postgres-before-snowflake.md).

## Dashboard

![Power BI dashboard: median price per m² in France](dashboard/images/page-1.png)

Three Power BI pages on 813,324 home sales of 2025. One finding: at median prices,
€200,000 buys about 167 m² of flat in Saint-Étienne and 21 m² in Paris.

More pages, the data model and how to open it: [dashboard/README.md](dashboard/README.md).

## One row per sale

DVF spreads a sale over several rows, and each row repeats the full price. Two cases
pull in opposite directions:

- A sale of three flats has one row per flat, so their surfaces must be **added up**.
- A house on a plot with two land types (say, building land and a garden) appears
  **twice**, so its surface must be counted once.

Silver first removes the repeats caused by land types, then sums the surfaces per sale
and divides the price by the total. Flats of the same size stay separate units when their
co-ownership lot numbers differ, or when their rows repeat within one land type. Sales
covering several communes get no price per m², because the price cannot be attributed to
one of them.

## dbt version

The silver and gold transformations also exist as a [dbt](https://docs.getdbt.com) project
in `dbt/`: three models, 8 unit tests for the price rules and 19 data tests. It reads the
bronze table and builds its own tables in a separate `dbt` schema, so it never touches
the pipeline's tables.

```bash
pip install -e ".[dev,dbt]"
cd dbt
dbt build --profiles-dir .
```

`dbt build` runs the tests between the models: if silver fails one, gold is not rebuilt.
CI checks that dbt and the SQL pipeline give identical silver and gold tables.

## Tech stack

- Python (ingestion, orchestration, data access)
- PostgreSQL 16, running in Docker
- dbt (models, unit tests, data tests)
- pytest (unit tests with mocked HTTP, integration tests against a real database)
- GitHub Actions (CI: lint, unit tests and integration tests on every pull request)
- Power BI (star schema, DAX measures, report saved as text files)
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

If you created the database before silver moved to one row per sale, drop the two
rebuildable tables, create them again with the loop above, then rerun the pipeline:

```bash
docker exec dvf_postgres psql -U dvf_user -d dvf -c "DROP TABLE bronze_dvf, silver_dvf"
```

If your database is older than the quality stage, add its status column (safe to repeat):

```bash
docker exec -i dvf_postgres psql -U dvf_user -d dvf < sql/pipeline_executions.sql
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
- Price per m² is right for sales with several units, repeated land types, same-size
  flats, outbuildings and several communes (`tests/test_price_per_m2.py`).
- Silver passes the data quality checks, and each check fails on data damaged on
  purpose (`tests/test_checks.py`).
- A successful run records every stage; a missing source file fails at bronze; a
  crash at silver is recorded and gold is never attempted; implausible prices stop
  the run and leave gold unchanged (`tests/test_pipeline.py`).
- The dbt models give the same silver and gold as the SQL pipeline, and a failed data
  test stops dbt before gold (`tests/test_dbt.py`, skipped if dbt is not installed).
- The dashboard tables group city districts, keep communes unknown to the geo API and
  use the right surface bands (`tests/test_export_dashboard.py`).
- The geo API client retries on timeouts and gives up cleanly (`tests/test_geo_api.py`).

CI runs all of these on every pull request, against a disposable Postgres 16.

## Known limitations

- Price per m² uses the built surface only: land and outbuildings are included in the
  price but not in the surface.
- The quality checks look at the whole file: they catch a broken load, not a few
  extreme prices, which remain in the source data.
- The SHA-256 is recorded but not compared with a reference, so it does not detect a
  corrupted download.
- One year per run, loaded in full: no multi-year or incremental loading yet.
- No scheduler: the pipeline is started by hand.
- The Parquet exports, S3 upload, Snowflake load and dashboard refresh are manual. The
  exports need `pip install -e ".[export]"`.
- The pipeline command still runs the plain SQL files; dbt is run separately.

## Project structure

```
dvf-elt/
├── src/dvf_elt/
│   ├── ingest/               # download, manifest, parsing, geo API client
│   ├── load/                 # bronze/silver/gold loaders, commune enrichment
│   ├── quality/              # data quality checks
│   ├── export/               # gold and dashboard tables to Parquet
│   ├── config.py             # source URL, database connection
│   ├── pipeline.py           # runs bronze -> silver -> checks -> gold -> enrichment
│   └── run_pipeline_cli.py   # command-line entry point
├── dbt/                      # dbt version of silver and gold
├── dashboard/                # Power BI report, with screenshots
├── sql/                      # table definitions, transformations, Snowflake setup
├── tests/                    # unit tests (mocked) + integration tests (real DB)
├── docker/                   # Postgres via docker compose
├── docs/adr/                 # design decisions
└── .github/workflows/        # CI
```
