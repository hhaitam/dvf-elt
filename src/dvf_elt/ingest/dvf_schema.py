from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class DvfTransaction:
    id_mutation: str
    numero_disposition: str | None
    id_parcelle: str | None
    lot1_numero: str | None
    date_mutation: date
    valeur_fonciere: float
    code_commune: str
    nom_commune: str
    type_local: str | None
    surface_reelle_bati: float | None
    nombre_pieces_principales: int | None
    nature_culture: str | None
    nature_culture_speciale: str | None
    surface_terrain: float | None

class DvfRowError(Exception):
    """Raised when a raw CSV row cannot be turned into a DvfTransaction."""