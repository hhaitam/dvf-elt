CREATE TABLE IF NOT EXISTS bronze_dvf (
    id_mutation TEXT NOT NULL,
    numero_disposition TEXT,
    id_parcelle TEXT,
    lot1_numero TEXT,
    date_mutation DATE,
    valeur_fonciere NUMERIC,
    code_commune TEXT,
    nom_commune TEXT,
    type_local TEXT,
    surface_reelle_bati NUMERIC,
    nombre_pieces_principales INT,
    nature_culture TEXT,
    nature_culture_speciale TEXT,
    surface_terrain NUMERIC,
    source_file TEXT,
    loaded_at TIMESTAMPTZ DEFAULT now()
);
