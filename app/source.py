"""Lee los datos del Ayuntamiento y comprueba que tienen sentido."""

import json
import re
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.config import TIMEZONE

USER_AGENT = "habra-bici/1.0 (+https://github.com/germanlanda/habra-bici)"
MAX_REJECTED_SHARE = 0.2


class SourceError(Exception):
    """La respuesta no se puede usar."""


@dataclass(frozen=True)
class Reading:
    station_id: int
    number: int | None
    name: str
    lat: float
    lon: float
    observed_at: datetime
    bikes: int
    docks: int
    in_service: bool


def download(url: str, attempts: int = 3, wait_seconds: float = 2) -> dict:
    """Descarga el JSON. Si falla, lo intenta de nuevo esperando cada vez más."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.load(response)
        except (OSError, ValueError) as error:
            if attempt == attempts:
                raise SourceError(f"No se pudo descargar: {error}") from error
            time.sleep(wait_seconds * attempt)
    raise AssertionError("unreachable")


def parse_time(text: str, fetched_at: datetime) -> datetime:
    """Convierte la hora de la fuente, que no indica su zona horaria.

    La noche de octubre en que se atrasa el reloj, las 2:30 ocurren dos veces.
    Se elige la que está más cerca del momento de la descarga.
    """
    local = datetime.fromisoformat(text)
    if local.tzinfo is not None:
        return local
    options = [local.replace(tzinfo=TIMEZONE, fold=fold) for fold in (0, 1)]
    # Se compara con timestamp() porque restar dos fechas de la misma zona
    # no tiene en cuenta el cambio de hora.
    return min(options, key=lambda option: abs(option.timestamp() - fetched_at.timestamp()))


def split_title(title: str) -> tuple[int | None, str]:
    """'100-Pza. del Carmen' -> (100, 'Pza. del Carmen')"""
    match = re.match(r"\s*(\d+)\s*-\s*(.+)", title)
    if match is None:
        return None, title.strip()
    return int(match[1]), match[2].strip()


def parse_station(item: dict, fetched_at: datetime) -> Reading:
    """Convierte una estación. Lanza un error si algún dato no es válido."""
    lon, lat = item["geometry"]["coordinates"]
    number, name = split_title(item["title"])
    reading = Reading(
        station_id=int(item["id"]),
        number=number,
        name=name,
        lat=float(lat),
        lon=float(lon),
        observed_at=parse_time(item["lastUpdated"], fetched_at),
        bikes=int(item["bicisDisponibles"]),
        docks=int(item["anclajesDisponibles"]),
        # La fuente trae otro campo, estadoEstacion, que dice "no operativa"
        # en estaciones que funcionan. Por eso se usa "estado".
        in_service=item["estado"] == "IN_SERVICE",
    )
    if not name:
        raise ValueError("sin nombre")
    if not 0 <= reading.bikes <= 500 or not 0 <= reading.docks <= 500:
        raise ValueError("número de bicis o huecos imposible")
    if not (41.4 < reading.lat < 41.9 and -1.2 < reading.lon < -0.6):
        raise ValueError("está fuera de Zaragoza")
    if reading.observed_at - fetched_at > timedelta(minutes=5):
        raise ValueError("la hora está en el futuro")
    return reading


def parse(payload: dict, fetched_at: datetime) -> tuple[list[Reading], list[str]]:
    """Devuelve las lecturas válidas y los motivos de las rechazadas."""
    try:
        items = payload["result"]
        total = payload["totalCount"]
    except (KeyError, TypeError) as error:
        raise SourceError("La respuesta no tiene el formato esperado") from error
    if not items:
        raise SourceError("La respuesta no trae estaciones")
    if total > len(items):
        raise SourceError(f"Faltan estaciones: hay {total} y han llegado {len(items)}")

    readings, rejected = [], []
    for item in items:
        try:
            readings.append(parse_station(item, fetched_at))
        except (KeyError, TypeError, ValueError) as error:
            station = item.get("id") if isinstance(item, dict) else None
            rejected.append(f"estación {station}: {type(error).__name__} {error}")
    if len(rejected) > len(items) * MAX_REJECTED_SHARE:
        raise SourceError(f"Demasiadas estaciones incorrectas ({len(rejected)}): {rejected[0]}")
    return readings, rejected
