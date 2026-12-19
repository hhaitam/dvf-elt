from datetime import date

import psycopg
import pytest

from dvf_elt import pipeline

pytestmark = pytest.mark.integration

AS_OF = date(2025, 1, 1)


def last_execution(conn_str):
    with psycopg.connect(conn_str) as conn:
        return conn.execute("""
            SELECT bronze_status, silver_status, quality_status, gold_status,
                   enrichment_status, finished_at IS NOT NULL
            FROM pipeline_executions ORDER BY id DESC LIMIT 1
        """).fetchone()


@pytest.fixture(autouse=True)
def no_geo_api(monkeypatch):
    monkeypatch.setattr(pipeline, "enrich_communes", lambda: (0, 0))


def test_successful_run_records_every_stage(warehouse, sample_csv, tmp_path):
    pipeline.run_pipeline(sample_csv, tmp_path / "bad.log", AS_OF)
    assert last_execution(warehouse) == (
        "success", "success", "success", "success", "success", True
    )


def test_missing_file_fails_at_bronze(warehouse, tmp_path):
    with pytest.raises(pipeline.PipelineError, match="bronze"):
        pipeline.run_pipeline(tmp_path / "missing.csv.gz", tmp_path / "bad.log", AS_OF)
    assert last_execution(warehouse) == (
        "failed", "pending", "pending", "pending", "pending", True
    )


def test_crash_in_silver_stops_before_gold(warehouse, sample_csv, tmp_path, monkeypatch):
    def crash(source_file):
        raise RuntimeError("simulated crash")

    monkeypatch.setattr(pipeline, "load_silver", crash)
    with pytest.raises(pipeline.PipelineError, match="silver"):
        pipeline.run_pipeline(sample_csv, tmp_path / "bad.log", AS_OF)
    assert last_execution(warehouse) == (
        "success", "failed", "pending", "pending", "pending", True
    )


def test_bad_prices_stop_the_run_and_leave_gold_untouched(
    warehouse, sample_csv, tmp_path, monkeypatch
):
    def gold():
        with psycopg.connect(warehouse) as conn:
            return conn.execute(
                "SELECT * FROM gold_commune_yearly_stats ORDER BY code_commune, year"
            ).fetchall()

    load_silver = pipeline.load_silver

    def load_silver_in_cents(source_file):
        rows = load_silver(source_file)
        with psycopg.connect(warehouse) as conn:
            conn.execute("UPDATE silver_dvf SET prix_m2 = prix_m2 * 100")
        return rows

    before = gold()
    monkeypatch.setattr(pipeline, "load_silver", load_silver_in_cents)
    try:
        with pytest.raises(pipeline.PipelineError, match="median_price_per_m2_is_plausible"):
            pipeline.run_pipeline(sample_csv, tmp_path / "bad.log", AS_OF)
    finally:
        load_silver(sample_csv.name)  # the warehouse is shared with the other tests

    assert last_execution(warehouse) == (
        "success", "success", "failed", "pending", "pending", True
    )
    assert before and gold() == before
