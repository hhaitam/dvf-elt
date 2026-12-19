import psycopg
import pytest

from dvf_elt.quality import checks

pytestmark = pytest.mark.integration


@pytest.fixture
def conn(warehouse):
    """Connection whose changes are always rolled back, so tests can damage the data."""
    connection = psycopg.connect(warehouse)
    yield connection
    connection.rollback()
    connection.close()


def test_silver_data_passes_all_quality_checks(warehouse, sample_csv):
    results = checks.run_all_checks(sample_csv.name)
    failed = [r for r in results if not r.passed]
    assert len(results) == 4
    assert not failed, f"Quality checks failed: {failed}"


def test_zero_price_is_detected(conn, sample_csv):
    conn.execute("UPDATE silver_dvf SET valeur_fonciere = 0")
    assert not checks.check_no_negative_or_zero_prices(conn, sample_csv.name).passed


def test_missing_commune_is_detected(conn, sample_csv):
    conn.execute("ALTER TABLE silver_dvf ALTER COLUMN code_commune DROP NOT NULL")
    conn.execute("UPDATE silver_dvf SET code_commune = NULL")
    assert not checks.check_no_nulls_in_required_columns(conn, sample_csv.name).passed


@pytest.mark.parametrize("new_price", ["prix_m2 * 100", "prix_m2 / 100", "NULL"])
def test_implausible_price_per_m2_is_detected(conn, sample_csv, new_price):
    conn.execute(f"UPDATE silver_dvf SET prix_m2 = {new_price}")
    assert not checks.check_median_price_per_m2_is_plausible(conn, sample_csv.name).passed


def test_rows_from_another_file_do_not_hide_an_empty_load(warehouse):
    with pytest.raises(checks.QualityError, match="row_count_not_suspiciously_low"):
        checks.enforce_quality("empty.csv.gz")
