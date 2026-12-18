"""One sale can span several DVF rows, each repeating the full price."""
import csv
import gzip

import psycopg
import pytest

from dvf_elt.load.load_bronze import load_file_to_bronze
from dvf_elt.load.load_silver import load_silver

pytestmark = pytest.mark.integration

BASE = {
    "id_mutation": "t-1", "numero_disposition": "000001", "id_parcelle": "P1",
    "lot1_numero": "",
    "date_mutation": "2025-03-01", "valeur_fonciere": "190000",
    "code_commune": "99001", "nom_commune": "Testville", "type_local": "Maison",
    "surface_reelle_bati": "190", "nombre_pieces_principales": "6",
    "nature_culture": "sols", "nature_culture_speciale": "", "surface_terrain": "500",
}


@pytest.fixture
def silver(warehouse, tmp_path):
    """Load rows through bronze and silver; return (nb_locaux, surface, prix_m2, type) per sale."""
    path = tmp_path / "dvf_price_cases.csv.gz"

    def load(*overrides):
        with gzip.open(path, "wt", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, BASE)
            writer.writeheader()
            writer.writerows(BASE | o for o in overrides)
        load_file_to_bronze(path, tmp_path / "bad.log")
        load_silver(path.name)
        with psycopg.connect(warehouse) as conn:
            return conn.execute("""
                SELECT nb_locaux, surface_reelle_bati, prix_m2, type_local
                FROM silver_dvf WHERE source_file = %s ORDER BY id_mutation
            """, (path.name,)).fetchall()

    yield load
    with psycopg.connect(warehouse) as conn:
        for table in ("bronze_dvf", "silver_dvf"):
            conn.execute(f"DELETE FROM {table} WHERE source_file = %s", (path.name,))


def test_surfaces_of_several_units_are_summed(silver):
    flats = [{"valeur_fonciere": "226000", "type_local": "Appartement", "surface_reelle_bati": s}
             for s in ("45", "43", "25")]
    assert silver(*flats) == [(3, 113, 2000, "Appartement")]


def test_unit_repeated_per_land_type_counts_once(silver):
    garden = {"nature_culture": "terrains d'agrément", "surface_terrain": "2452"}
    assert silver({}, garden) == [(1, 190, 1000, "Maison")]


def test_identical_flats_are_separate_units(silver):
    flat = {"valeur_fonciere": "66000", "type_local": "Appartement", "surface_reelle_bati": "33"}
    garden = {"nature_culture": "jardins"}
    assert silver(flat, flat, flat | garden, flat | garden) == [(2, 66, 1000, "Appartement")]


def test_same_size_flats_in_different_lots_are_separate_units(silver):
    flat = {"valeur_fonciere": "178000", "type_local": "Appartement", "surface_reelle_bati": "89"}
    with_garden = {"lot1_numero": "42", "nature_culture": "terrains d'agrément"}
    assert silver(flat | {"lot1_numero": "36"}, flat | with_garden) == [(2, 178, 1000, "Appartement")]


def test_outbuilding_without_surface_does_not_change_price(silver):
    garage = {"type_local": "Dépendance", "surface_reelle_bati": "", "nombre_pieces_principales": "0"}
    assert silver({}, garage) == [(1, 190, 1000, "Maison")]


def test_sale_across_communes_has_no_price(silver):
    other = {"id_parcelle": "P2", "code_commune": "99002", "nom_commune": "Autreville"}
    assert silver({}, other) == [(2, 380, None, "Maison")]


def test_two_sales_with_same_price_and_surface_are_both_kept(silver):
    assert silver({}, {"id_mutation": "t-2"}) == [(1, 190, 1000, "Maison")] * 2
