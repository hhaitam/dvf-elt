-- One row per sale (id_mutation).
CREATE TABLE IF NOT EXISTS silver_dvf (
    id_mutation TEXT NOT NULL,
    date_mutation DATE NOT NULL,
    valeur_fonciere NUMERIC NOT NULL,
    code_commune TEXT NOT NULL,
    nom_commune TEXT NOT NULL,
    type_local TEXT,               -- 'Mixte' when the sale combines several built types
    nb_locaux INT NOT NULL,        -- units with a built surface
    surface_reelle_bati NUMERIC,   -- total over those units
    prix_m2 NUMERIC,
    source_file TEXT NOT NULL,
    loaded_at TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (source_file, id_mutation)
);
