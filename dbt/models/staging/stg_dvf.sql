-- Rows that can be priced and dated; the rest cannot be used downstream.
select
    source_file,
    id_mutation,
    numero_disposition,
    id_parcelle,
    lot1_numero,
    date_mutation,
    valeur_fonciere,
    code_commune,
    nom_commune,
    type_local,
    surface_reelle_bati,
    nombre_pieces_principales,
    nature_culture,
    nature_culture_speciale,
    surface_terrain
from {{ source('bronze', 'bronze_dvf') }}
where valeur_fonciere > 0
  and date_mutation is not null
