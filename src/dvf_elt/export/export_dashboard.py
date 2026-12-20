"""Export the three tables read by the Power BI dashboard (see dashboard/README.md).

Scope: sales of exactly one house or one flat, so that price and surface describe
the same home. Extreme prices per m² are left out.
"""
import argparse
import logging
from pathlib import Path
from typing import Any

import pandas as pd
import psycopg

from dvf_elt.config import CONN_STR, DVF_YEAR
from dvf_elt.ingest.geo_api import fetch_all_communes

log = logging.getLogger(__name__)

MIN_PRICE_M2, MAX_PRICE_M2 = 100, 30_000
SURFACE_BANDS = ["1. Moins de 30 m²", "2. 30 à 49 m²", "3. 50 à 79 m²", "4. 80 à 119 m²", "5. 120 m² et plus"]
CITY_SIZES = [
    "1. Moins de 2 000 hab.", "2. 2 000 à 10 000 hab.", "3. 10 000 à 50 000 hab.",
    "4. 50 000 à 200 000 hab.", "5. 200 000 hab. et plus",
]
MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]

SALES_SQL = """
    SELECT date_mutation AS date_vente, code_commune, nom_commune, type_local AS type_bien,
           valeur_fonciere::float8 AS prix_vente, surface_reelle_bati::float8 AS surface_m2,
           prix_m2::float8 AS prix_m2
    FROM silver_dvf
    WHERE nb_locaux = 1
      AND type_local IN ('Maison', 'Appartement')
      AND prix_m2 BETWEEN %s AND %s
      AND date_mutation >= make_date(%s, 1, 1) AND date_mutation < make_date(%s, 1, 1)
"""


def read_sales(conn: psycopg.Connection, year: int) -> pd.DataFrame:
    cur = conn.execute(SALES_SQL, (MIN_PRICE_M2, MAX_PRICE_M2, year, year + 1))
    return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])


def build_sales(sales: pd.DataFrame) -> pd.DataFrame:
    """Fact table: one row per sale."""
    out = sales.drop(columns="nom_commune")
    bands = pd.cut(out.surface_m2, [0, 30, 50, 80, 120, float("inf")], right=False, labels=SURFACE_BANDS)
    return out.assign(tranche_surface=bands.astype(object))


def build_communes(sales: pd.DataFrame, geo: list[dict[str, Any]]) -> pd.DataFrame:
    """One row per commune that has sales. Old communes unknown to the geo API keep their DVF name."""
    ref = pd.DataFrame([
        {
            "code_commune": c["code"],
            "commune": c["nom"],
            "code_departement": c["departement"]["code"],
            "population": c.get("population"),
            "longitude": c["centre"]["coordinates"][0],
            "latitude": c["centre"]["coordinates"][1],
        }
        for c in geo if c.get("departement") and c.get("centre")
    ]).drop_duplicates("code_commune")
    departments = {c["departement"]["code"]: (c["departement"]["nom"], c["region"]["nom"])
                   for c in geo if c.get("departement") and c.get("region")}

    dim = sales.groupby("code_commune", as_index=False).nom_commune.first()
    dim = dim.merge(ref, on="code_commune", how="left")
    from_code = dim.code_commune.map(lambda code: code[:3] if code.startswith("97") else code[:2])
    dim["code_departement"] = dim.code_departement.fillna(from_code)
    name = dim.commune.fillna(dim.nom_commune)
    # The department number tells homonyms apart; districts are grouped into one city.
    suffix = " (" + dim.code_departement + ")"
    dim["commune"] = name + suffix
    dim["ville"] = name.str.replace(r" \d+(er|e) Arrondissement$", "", regex=True) + suffix
    dim["departement"] = dim.code_departement.map(lambda d: departments[d][0])
    dim["region"] = dim.code_departement.map(lambda d: departments[d][1])

    city_population = dim.population.astype(float).groupby(dim.ville).transform("sum", min_count=1)
    sizes = pd.cut(city_population, [0, 2_000, 10_000, 50_000, 200_000, float("inf")], right=False, labels=CITY_SIZES)
    dim["taille_ville"] = sizes.astype(object).where(city_population.notna(), "Inconnue")
    dim["zone"] = dim.code_departement.str.startswith("97").map({True: "Outre-mer", False: "Métropole"})
    dim["population"] = dim.population.astype("Int64")
    return dim[["code_commune", "commune", "ville", "code_departement", "departement", "region",
                "population", "latitude", "longitude", "taille_ville", "zone"]]


def build_calendar(year: int) -> pd.DataFrame:
    days = pd.date_range(f"{year}-01-01", f"{year}-12-31")
    return pd.DataFrame({
        "date": days.date,
        "mois_num": days.month,
        "mois": [MONTHS[m - 1] for m in days.month],
        "trimestre": [f"T{q}" for q in days.quarter],
    })


def export_dashboard(out_dir: Path, year: int = DVF_YEAR) -> None:
    with psycopg.connect(CONN_STR) as conn:
        sales = read_sales(conn, year)
    if sales.empty:
        raise RuntimeError(f"no sales found for {year}: run the pipeline first")

    tables = {
        "ventes": build_sales(sales),
        "communes": build_communes(sales, fetch_all_communes()),
        "calendrier": build_calendar(year),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_parquet(out_dir / f"{name}.parquet", index=False)
        log.info("exported %d rows to %s.parquet", len(df), name)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("dashboard/data"))
    export_dashboard(parser.parse_args().out)
