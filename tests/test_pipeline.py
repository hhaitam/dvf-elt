from datetime import date

import psycopg
import pytest

from dvf_elt import pipeline

pytestmark = pytest.mark.integration

AS_OF = date(2025, 1, 1)


def last_execution(conn_str):
    with psycopg.connect(conn_str) as conn:
        return conn.execute("""
            SELECT bronze_status, silver_status, gold_status, enrichment_status,
                   finished_at IS NOT NULL
            FROM pipeline_executions ORDER BY id DESC LIMIT 1
        """).fetchone()


@pytest.fixture(autouse=True)
def no_geo_api(monkeypatch):
    monkeypatch.setattr(pipeline, "enrich_communes", lambda: (0, 0))


def test_successful_run_records_every_stage(warehouse, sample_csv, tmp_path):
    pipeline.run_pipeline(sample_csv, tmp_path / "bad.log", AS_OF)
    assert last_execution(warehouse) == ("success", "success", "success", "success", True)


def test_missing_file_fails_at_bronze(warehouse, tmp_path):
    with pytest.raises(pipeline.PipelineError, match="bronze"):
        pipeline.run_pipeline(tmp_path / "missing.csv.gz", tmp_path / "bad.log", AS_OF)
    assert last_execution(warehouse) == ("failed", "pending", "pending", "pending", True)


def test_crash_in_silver_stops_before_gold(warehouse, sample_csv, tmp_path, monkeypatch):
    def crash(source_file):
        raise RuntimeError("simulated crash")

    monkeypatch.setattr(pipeline, "load_silver", crash)
    with pytest.raises(pipeline.PipelineError, match="silver"):
        pipeline.run_pipeline(sample_csv, tmp_path / "bad.log", AS_OF)
    assert last_execution(warehouse) == ("success", "failed", "pending", "pending", True)
