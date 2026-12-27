"""Importa historial de CityBikes, para no esperar semanas a tener datos.

CityBikes (https://data.citybik.es) guarda desde hace años el estado de las
estaciones de muchas ciudades y publica un archivo por mes. Sus datos tienen
licencia ODbL y obligan a citarlos.

Cada fila del archivo es un CAMBIO en una estación, no una lectura periódica.
Contar filas daría más peso a las estaciones y horas con más movimiento. Por eso
aquí se reconstruye qué había cada 5 minutos, igual que hace el recolector.

Se ejecuta con: python -m app.importer --months 3
"""

import argparse
import json
import re
import tempfile
import urllib.error
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import psycopg
import pyarrow.compute as pc
import pyarrow.parquet as pq

from app import config, db
from app.source import USER_AGENT, split_title

STEP = np.timedelta64(5, "m")
# Si nadie cambia en toda la ciudad durante este tiempo, se supone que
# CityBikes no estaba recogiendo, y ese rato no se rellena.
MAX_SILENCE = np.timedelta64(30, "m")
# Donde ya hay una recogida propia no hace falta la de CityBikes.
NEAR_OWN = np.timedelta64(5, "m")


@dataclass(frozen=True)
class MonthFile:
    month: date
    url: str


def available_months(base_url: str) -> list[MonthFile]:
    """Los archivos de Zaragoza publicados, del más antiguo al más reciente."""
    files = []
    for year in range(2024, datetime.now(UTC).year + 1):
        try:
            listing = json.loads(fetch(f"{base_url}/{year}/").decode())
        except urllib.error.HTTPError as error:
            if error.code == 404:  # en enero puede no existir aún la carpeta del año
                continue
            raise
        for item in listing:
            if match := re.fullmatch(r"(\d{4})(\d{2})-bizi-stats\.parquet", item["name"]):
                month = date(int(match[1]), int(match[2]), 1)
                files.append(MonthFile(month, f"{base_url}/{year}/{item['name']}"))
    return sorted(files, key=lambda file: file.month)


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def next_month(month: date) -> date:
    return date(month.year + month.month // 12, month.month % 12 + 1, 1)


def utc64(moment: date) -> np.datetime64:
    return np.datetime64(moment, "us")


def valid_moments(events: np.ndarray, own: np.ndarray, start, end) -> np.ndarray:
    """Los momentos, cada 5 minutos, que hay que rellenar.

    `events` son las horas de todos los cambios de la ciudad y `own`, las de
    nuestras propias recogidas. Los dos, ordenados.
    """
    grid = np.arange(start, end, STEP)
    position = np.searchsorted(events, grid, side="right")
    previous = np.concatenate([[np.datetime64("1970-01-01", "us")], events])[position]
    following = np.concatenate([events, [np.datetime64("2200-01-01", "us")]])[position]
    keep = following - previous <= MAX_SILENCE
    if len(own) > 0:
        index = np.searchsorted(own, grid)
        before = own[np.clip(index - 1, 0, len(own) - 1)]
        after = own[np.clip(index, 0, len(own) - 1)]
        keep &= np.minimum(np.abs(grid - before), np.abs(after - grid)) > NEAR_OWN
    return grid[keep]


def stations_in(path: Path) -> Iterator[dict]:
    """Los cambios de cada estación, en orden.

    Lee el archivo por trozos y solo se queda con números: los textos ocupan casi
    todo y no cabrían en un servidor pequeño.
    """
    parts, latest = [], {}
    columns = ["nuid", "name", "latitude", "longitude", "bikes", "free", "extra", "timestamp"]
    for batch in pq.ParquetFile(path).iter_batches(batch_size=50_000, columns=columns):
        ids = batch["nuid"].cast("int64").to_numpy()
        stopped = pc.match_substring_regex(batch["extra"].cast("string"), r'"renting": ?false')
        parts.append(
            (
                ids,
                batch["timestamp"].to_numpy(zero_copy_only=False).astype("datetime64[us]"),
                batch["bikes"].to_numpy(),
                batch["free"].to_numpy(),
                ~stopped.to_numpy(zero_copy_only=False),
            )
        )
        for row in np.flatnonzero(np.r_[ids[1:] != ids[:-1], True]).tolist():
            latest[int(ids[row])] = tuple(
                batch[name][row].as_py() for name in ("name", "latitude", "longitude")
            )

    ids, times, bikes, docks, renting = (np.concatenate(column) for column in zip(*parts, strict=True))
    order = np.lexsort((times, ids))  # una estación puede venir en dos trozos
    ids, times, bikes, docks, renting = (a[order] for a in (ids, times, bikes, docks, renting))
    starts = np.flatnonzero(np.r_[True, ids[1:] != ids[:-1]])
    for start, end in zip(starts, np.r_[starts[1:], len(ids)], strict=True):
        title, lat, lon = latest[int(ids[start])]
        yield {
            "id": int(ids[start]),
            "title": title,
            "lat": lat,
            "lon": lon,
            "times": times[start:end],
            "bikes": bikes[start:end],
            "docks": docks[start:end],
            # Sin bicis ni huecos a la vez, la estación no estaba funcionando.
            "in_service": renting[start:end] & (bikes[start:end] + docks[start:end] > 0),
        }


def import_month(conn: psycopg.Connection, path: Path, month: date) -> int:
    """Importa un mes entero o nada. Devuelve cuántas lecturas se han añadido."""
    stations = list(stations_in(path))
    events = np.unique(np.concatenate([station["times"] for station in stations]))
    own = np.array(
        [
            np.datetime64(moment.astimezone(UTC).replace(tzinfo=None), "us")
            for moment in db.own_collections(conn)
        ],
        dtype="datetime64[us]",
    )
    moments = valid_moments(events, own, utc64(month), utc64(next_month(month)))

    with conn.transaction(), conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE incoming (LIKE readings) ON COMMIT DROP")
        for station in stations:
            number, name = split_title(station["title"])
            cur.execute(
                """
                INSERT INTO stations (id, number, name, lat, lon, last_seen)
                VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING
                """,
                (
                    station["id"], number, name, station["lat"], station["lon"],
                    station["times"][-1].item().replace(tzinfo=UTC),
                ),
            )  # fmt: skip
            # El último cambio anterior a cada momento dice cómo estaba entonces.
            index = np.searchsorted(station["times"], moments, side="right") - 1
            known = index >= 0  # antes del primer cambio del mes no se sabe
            index, when = index[known], moments[known]
            with cur.copy(
                "COPY incoming (station_id, observed_at, bikes, docks, in_service) FROM STDIN"
            ) as copy:
                for moment, bikes, docks, in_service in zip(
                    when.tolist(),
                    station["bikes"][index].tolist(),
                    station["docks"][index].tolist(),
                    station["in_service"][index].tolist(),
                    strict=True,
                ):
                    copy.write_row((station["id"], moment.replace(tzinfo=UTC), bikes, docks, in_service))
        cur.execute("INSERT INTO readings SELECT * FROM incoming ON CONFLICT DO NOTHING")
        added = cur.rowcount
        cur.execute("INSERT INTO imports (month, readings) VALUES (%s, %s)", (month, added))
    return added


def run(conn: psycopg.Connection, base_url: str, months: int) -> None:
    db.create_schema(conn)
    done = set(db.imported_months(conn))
    wanted = available_months(base_url)[-months:]
    if not wanted:
        raise SystemExit("CityBikes no tiene archivos de Zaragoza.")
    for file in wanted:
        if file.month in done:
            print(f"{file.month:%Y-%m}: ya estaba importado", flush=True)
            continue
        print(f"{file.month:%Y-%m}: descargando...", flush=True)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "month.parquet"
            path.write_bytes(fetch(file.url))
            print(f"{file.month:%Y-%m}: guardando, puede tardar un par de minutos...", flush=True)
            added = import_month(conn, path, file.month)
        print(f"{file.month:%Y-%m}: {added:,} lecturas".replace(",", "."), flush=True)
    conn.execute("ANALYZE readings")


def main() -> None:
    parser = argparse.ArgumentParser(description="Importa historial de CityBikes.")
    parser.add_argument("--months", type=int, default=3, help="cuántos meses, contando desde el último")
    months = parser.parse_args().months
    if months < 1:
        parser.error("--months debe ser 1 o más")
    if config.DEMO:
        raise SystemExit("La demostración usa datos inventados: no se mezclan con los reales.")
    with psycopg.connect(config.DATABASE_URL, autocommit=True) as conn:
        run(conn, config.CITYBIKES_URL, months)


if __name__ == "__main__":
    main()
