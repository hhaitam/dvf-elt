import os
from datetime import date
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

ADMIN_CONN_STR = "host=localhost port=5432 dbname=dvf user=dvf_user password=dvf_pass"
TEST_DB = "dvf_test"

# Must be set before any dvf_elt module is imported: tests never touch the real database.
os.environ["DVF_CONN_STR"] = make_conninfo(ADMIN_CONN_STR, dbname=TEST_DB)

SAMPLE = Path("tests/fixtures/dvf_sample.csv.gz")
TABLES = ["bronze_dvf", "silver_dvf", "gold_dvf", "pipeline_runs", "pipeline_executions", "commune_reference"]


@pytest.fixture(scope="session")
def sample_csv() -> Path:
    return SAMPLE


@pytest.fixture(scope="session")
def warehouse(sample_csv, tmp_path_factory) -> str:
    """Fresh test database with the sample loaded through bronze, silver and gold."""
    from dvf_elt.config import CONN_STR
    from dvf_elt.load.load_bronze import load_file_to_bronze
    from dvf_elt.load.load_gold import load_gold
    from dvf_elt.load.load_silver import load_silver

    with psycopg.connect(ADMIN_CONN_STR, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {TEST_DB}")
    with psycopg.connect(CONN_STR) as conn:
        for table in TABLES:
            conn.execute(Path(f"sql/{table}.sql").read_text())

    load_file_to_bronze(sample_csv, tmp_path_factory.mktemp("quarantine") / "bad.log")
    load_silver(sample_csv.name)
    load_gold(date(2025, 1, 1))
    return CONN_STR
