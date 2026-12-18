import psycopg
import pytest

from dvf_elt.load.load_bronze import CONN_STR, load_file_to_bronze

pytestmark = pytest.mark.integration  # marks this as needing a real DB

def test_loading_same_file_twice_does_not_duplicate_rows(warehouse, sample_csv, tmp_path):
    csv_path = sample_csv
    quarantine_path = tmp_path / "bad.log"

    n1 = load_file_to_bronze(csv_path, quarantine_path)
    n2 = load_file_to_bronze(csv_path, quarantine_path)

    assert n1 == n2 > 0

    with psycopg.connect(CONN_STR) as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM bronze_dvf WHERE source_file = %s", (csv_path.name,))
        count = cur.fetchone()[0]

    assert count == n2