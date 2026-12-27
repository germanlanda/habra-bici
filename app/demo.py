"""Rellena la base de datos con un historial INVENTADO, para probar la página sin esperar.

Las 14 estaciones son reales (Ayuntamiento de Zaragoza, 26/12/2026 a las 19:41).
El historial no lo es: sale de un patrón simple y de números al azar.
"""

import json
import math
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg

from app import config, db, source

STATIONS = Path(__file__).with_name("demo_stations.json")
DAYS = 28
EVERY = timedelta(minutes=15)
# En la demo, estas se llenan por la mañana y las demás se vacían.
DESTINATIONS = {85, 84, 83, 82, 74, 73}


def occupancy(station_id: int, local: datetime) -> float:
    """Parte de los anclajes con bici, entre 0 y 1."""
    hour = local.hour + local.minute / 60
    # Vale 1 hacia las 13:00 y 0 de madrugada.
    midday = math.exp(-(((hour - 13) / 5) ** 2))
    if local.isoweekday() >= 6:
        midday *= 0.4
    return 0.25 + 0.75 * midday if station_id in DESTINATIONS else 0.7 - 0.75 * midday


def invented_history(now: datetime) -> list[source.Reading]:
    payload = json.loads(STATIONS.read_text(encoding="utf-8"))
    stations, _ = source.parse(payload, datetime(2026, 12, 26, 18, 41, tzinfo=UTC))
    rng = random.Random(7)
    history = []
    for step in range(int(timedelta(days=DAYS) / EVERY), -1, -1):
        moment = now - step * EVERY
        for s in stations:
            total = s.bikes + s.docks
            share = occupancy(s.station_id, moment.astimezone(config.TIMEZONE)) + rng.gauss(0, 0.13)
            bikes = min(total, max(0, round(share * total)))
            history.append(
                source.Reading(
                    s.station_id, s.number, s.name, s.lat, s.lon,
                    moment, bikes, total - bikes, True,
                )
            )  # fmt: skip
    return history


def main() -> None:
    if not config.DEMO:
        raise SystemExit("Solo se puede usar con DEMO=true, para no mezclarlo con datos reales.")
    now = datetime.now(UTC)
    with psycopg.connect(config.DATABASE_URL) as conn:
        db.create_schema(conn)
        inserted = db.save_readings(conn, invented_history(now), now)
        db.log_collection(conn, now, ok=True, received=14, inserted=inserted)
    print(f"{inserted} lecturas inventadas")


if __name__ == "__main__":
    main()
