-- DVF spreads one sale over several rows, each repeating the full sale price:
--   * one row per unit (flat, house, business premises...), and
--   * the same unit again for every land type (nature_culture) of its parcel.
-- So units are deduplicated across land types first, then summed per sale.

DELETE FROM silver_dvf WHERE source_file = %(source_file)s;

INSERT INTO silver_dvf
    (id_mutation, date_mutation, valeur_fonciere, code_commune, nom_commune,
     type_local, nb_locaux, surface_reelle_bati, prix_m2, source_file)
WITH numbered AS (
    -- Identical rows within one land type are distinct units (e.g. two 33 m2 flats):
    -- number them so the deduplication below keeps both.
    SELECT
        *,
        row_number() OVER (
            PARTITION BY id_mutation, numero_disposition, id_parcelle, lot1_numero,
                         code_commune, type_local, surface_reelle_bati, nombre_pieces_principales,
                         nature_culture, nature_culture_speciale, surface_terrain
        ) AS unit_no
    FROM bronze_dvf
    WHERE source_file = %(source_file)s
      AND valeur_fonciere > 0
      AND date_mutation IS NOT NULL
),
units AS (
    SELECT DISTINCT
        id_mutation, numero_disposition, id_parcelle, lot1_numero, date_mutation,
        valeur_fonciere, code_commune, nom_commune, type_local, surface_reelle_bati,
        nombre_pieces_principales, unit_no
    FROM numbered
),
sales AS (
    SELECT
        id_mutation,
        min(date_mutation) AS date_mutation,
        max(valeur_fonciere) AS valeur_fonciere,
        min(code_commune) AS code_commune,
        (array_agg(nom_commune ORDER BY code_commune))[1] AS nom_commune,
        count(DISTINCT code_commune) AS nb_communes,
        CASE count(DISTINCT type_local) FILTER (WHERE surface_reelle_bati > 0)
            WHEN 0 THEN min(type_local)
            WHEN 1 THEN min(type_local) FILTER (WHERE surface_reelle_bati > 0)
            ELSE 'Mixte'
        END AS type_local,
        count(*) FILTER (WHERE surface_reelle_bati > 0) AS nb_locaux,
        sum(surface_reelle_bati) FILTER (WHERE surface_reelle_bati > 0) AS surface_reelle_bati
    FROM units
    GROUP BY id_mutation
)
SELECT
    id_mutation, date_mutation, valeur_fonciere, code_commune, nom_commune,
    type_local, nb_locaux, surface_reelle_bati,
    -- A price covering several communes cannot be attributed to one of them.
    CASE WHEN nb_communes = 1 THEN round(valeur_fonciere / surface_reelle_bati, 2) END AS prix_m2,
    %(source_file)s
FROM sales;
