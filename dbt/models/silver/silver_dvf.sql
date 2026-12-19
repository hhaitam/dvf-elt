{{ config(indexes=[{'columns': ['source_file', 'id_mutation'], 'unique': true}]) }}

-- DVF spreads one sale over several rows, each repeating the full sale price:
--   * one row per unit (flat, house, business premises...), and
--   * the same unit again for every land type (nature_culture) of its parcel.
-- So units are deduplicated across land types first, then summed per sale.

with numbered as (

    -- Identical rows within one land type are distinct units (e.g. two 33 m2 flats):
    -- number them so the deduplication below keeps both.
    select
        *,
        row_number() over (
            partition by
                source_file, id_mutation, numero_disposition, id_parcelle, lot1_numero,
                code_commune, type_local, surface_reelle_bati, nombre_pieces_principales,
                nature_culture, nature_culture_speciale, surface_terrain
        ) as unit_no
    from {{ ref('stg_dvf') }}

),

units as (

    select distinct
        source_file, id_mutation, numero_disposition, id_parcelle, lot1_numero,
        date_mutation, valeur_fonciere, code_commune, nom_commune, type_local,
        surface_reelle_bati, nombre_pieces_principales, unit_no
    from numbered

),

sales as (

    select
        source_file,
        id_mutation,
        min(date_mutation) as date_mutation,
        max(valeur_fonciere) as valeur_fonciere,
        min(code_commune) as code_commune,
        (array_agg(nom_commune order by code_commune))[1] as nom_commune,
        count(distinct code_commune) as nb_communes,
        case count(distinct type_local) filter (where surface_reelle_bati > 0)
            when 0 then min(type_local)
            when 1 then min(type_local) filter (where surface_reelle_bati > 0)
            else 'Mixte'
        end as type_local,
        count(*) filter (where surface_reelle_bati > 0) as nb_locaux,
        sum(surface_reelle_bati) filter (where surface_reelle_bati > 0) as surface_reelle_bati
    from units
    group by source_file, id_mutation

)

select
    source_file,
    id_mutation,
    date_mutation,
    valeur_fonciere,
    code_commune,
    nom_commune,
    type_local,
    nb_locaux::int as nb_locaux,
    surface_reelle_bati,
    -- A price covering several communes cannot be attributed to one of them.
    case
        when nb_communes = 1 then round(valeur_fonciere / surface_reelle_bati, 2)
    end as prix_m2
from sales
