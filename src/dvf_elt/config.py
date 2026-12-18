import os
from pathlib import Path

DATA_RAW = Path("data/raw")
DVF_URL = "https://files.data.gouv.fr/geo-dvf/latest/csv/2025/full.csv.gz"
DVF_YEAR = 2025  # adjust to whatever year you picked

# Defaults match docker/docker-compose.yml; set DVF_CONN_STR to use another database.
CONN_STR = os.environ.get(
    "DVF_CONN_STR",
    "host=localhost port=5432 dbname=dvf user=dvf_user password=dvf_pass",
)
