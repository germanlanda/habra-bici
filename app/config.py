"""Configuración. Todo se puede cambiar con variables de entorno."""

import os
from zoneinfo import ZoneInfo

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://bici:bici@localhost:5432/bici")

SOURCE_URL = os.environ.get(
    "SOURCE_URL",
    "https://www.zaragoza.es/sede/servicio/urbanismo-infraestructuras/estacion-bicicleta.json"
    "?rows=1000&fl=id,title,estado,bicisDisponibles,anclajesDisponibles,geometry,lastUpdated",
)
COLLECT_EVERY_SECONDS = int(os.environ.get("COLLECT_EVERY_SECONDS", "300"))

# Historial de CityBikes, un archivo por mes.
CITYBIKES_URL = os.environ.get("CITYBIKES_URL", "https://data.citybik.es/dumps/by-network")

# Con DEMO=true la página avisa de que el historial es inventado.
DEMO = os.environ.get("DEMO", "false").lower() == "true"

TIMEZONE = ZoneInfo("Europe/Madrid")

# Días distintos que hacen falta para dar un porcentaje por bueno.
MIN_DAYS = 3
