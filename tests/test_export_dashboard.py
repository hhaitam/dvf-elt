from datetime import date

import pytest

pd = pytest.importorskip("pandas")

from dvf_elt.export.export_dashboard import build_calendar, build_communes, build_sales  # noqa: E402


def geo(code, name, dep, dep_name, region, population):
    return {"code": code, "nom": name, "population": population,
            "departement": {"code": dep, "nom": dep_name}, "region": {"nom": region},
            "centre": {"coordinates": [2.0, 48.0]}}


GEO = [
    geo("75101", "Paris 1er Arrondissement", "75", "Paris", "Île-de-France", 150_000),
    geo("75102", "Paris 2e Arrondissement", "75", "Paris", "Île-de-France", 100_000),
    geo("97411", "Saint-Denis", "974", "La Réunion", "La Réunion", 150_000),
]


def sales(*communes, surface=40.0):
    return pd.DataFrame({
        "date_vente": date(2025, 7, 1), "code_commune": list(communes), "nom_commune": "Nom DVF",
        "type_bien": "Appartement", "prix_vente": 200_000.0, "surface_m2": surface, "prix_m2": 5_000.0,
    })


def test_districts_are_grouped_into_one_city_with_its_total_population():
    dim = build_communes(sales("75101", "75102", "75102"), GEO)

    assert len(dim) == 2  # one row per commune, not per sale
    assert set(dim.ville) == {"Paris (75)"}
    assert set(dim.taille_ville) == {"5. 200 000 hab. et plus"}


def test_commune_unknown_to_the_geo_api_keeps_its_dvf_name_and_department():
    row = build_communes(sales("75101", "75999"), GEO).set_index("code_commune").loc["75999"]

    assert (row.commune, row.departement, row.region) == ("Nom DVF (75)", "Paris", "Île-de-France")
    assert row.taille_ville == "Inconnue"
    assert pd.isna(row.latitude)


def test_overseas_departments_use_three_digits():
    row = build_communes(sales("97411"), GEO).iloc[0]

    assert (row.commune, row.zone) == ("Saint-Denis (974)", "Outre-mer")


@pytest.mark.parametrize("surface, band", [
    (29.9, "1. Moins de 30 m²"), (30.0, "2. 30 à 49 m²"), (79.9, "3. 50 à 79 m²"), (120.0, "5. 120 m² et plus"),
])
def test_surface_band_limits(surface, band):
    assert build_sales(sales("75101", surface=surface)).tranche_surface.item() == band


def test_calendar_covers_every_day_of_the_year():
    cal = build_calendar(2025)

    assert len(cal) == 365
    assert cal.iloc[-1].tolist() == [date(2025, 12, 31), 12, "déc.", "T4"]
