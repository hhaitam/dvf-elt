"""The dbt models must give the same silver and gold as the SQL files."""
import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict

pytest.importorskip("dbt", reason="needs the dbt extra: pip install -e '.[dev,dbt]'")

pytestmark = pytest.mark.integration

SILVER = """source_file, id_mutation, date_mutation, valeur_fonciere, code_commune, nom_commune,
            type_local, nb_locaux, surface_reelle_bati, prix_m2"""
GOLD = """code_commune, nom_commune, year, nb_transactions,
          avg_prix_m2, median_prix_m2, min_prix_m2, max_prix_m2"""


def dbt_build(conn_str, target_dir):
    db = conninfo_to_dict(conn_str)
    env = os.environ | {
        "DVF_DB_HOST": db["host"], "DVF_DB_PORT": str(db["port"]), "DVF_DB_NAME": db["dbname"],
        "DVF_DB_USER": db["user"], "DVF_DB_PASSWORD": db["password"],
    }
    return subprocess.run(
        [str(Path(sys.executable).parent / "dbt"), "--no-use-colors", "build",
         "--profiles-dir", ".", "--target-path", str(target_dir), "--log-path", str(target_dir)],
        cwd="dbt", env=env, capture_output=True, text=True,
    )


@pytest.fixture(scope="module")
def built(warehouse, tmp_path_factory):
    result = dbt_build(warehouse, tmp_path_factory.mktemp("dbt"))
    assert result.returncode == 0, result.stdout
    return warehouse


@pytest.mark.parametrize("table, columns", [
    ("silver_dvf", SILVER),
    ("gold_commune_yearly_stats", GOLD),
])
def test_dbt_matches_the_sql_pipeline(built, table, columns):
    with psycopg.connect(built) as conn:
        sql = conn.execute(f"SELECT {columns} FROM public.{table} ORDER BY 1, 2, 3").fetchall()
        dbt = conn.execute(f"SELECT {columns} FROM dbt.{table} ORDER BY 1, 2, 3").fetchall()
    assert sql
    assert dbt == sql


def test_failed_data_test_stops_dbt_before_gold(built, tmp_path):
    def gold():
        with psycopg.connect(built) as conn:
            return conn.execute(
                f"SELECT {GOLD} FROM dbt.gold_commune_yearly_stats ORDER BY 1, 3"
            ).fetchall()

    def scale_prices(factor):
        with psycopg.connect(built) as conn:
            conn.execute("UPDATE bronze_dvf SET valeur_fonciere = valeur_fonciere * %s", (factor,))

    before = gold()
    scale_prices(100)
    try:
        result = dbt_build(built, tmp_path)
    finally:
        scale_prices("0.01")

    assert result.returncode == 1, result.stdout
    assert "median_between_silver_dvf_prix_m2" in result.stdout
    assert before and gold() == before
