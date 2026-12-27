"""Todo el SQL del proyecto."""

from datetime import date, datetime
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from app.source import Reading

SCHEMA = Path(__file__).resolve().parent.parent / "sql" / "schema.sql"


def create_schema(conn: psycopg.Connection) -> None:
    with conn.transaction():
        # El recolector y la API arrancan a la vez: el segundo espera al primero.
        conn.execute("SELECT pg_advisory_xact_lock(20261226)")
        conn.execute(SCHEMA.read_text(encoding="utf-8"))


def save_readings(conn: psycopg.Connection, readings: list[Reading], seen_at: datetime) -> int:
    """Guarda una recogida completa o nada. Devuelve cuántas lecturas eran nuevas."""
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO stations (id, number, name, lat, lon, last_seen)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                number = EXCLUDED.number, name = EXCLUDED.name,
                lat = EXCLUDED.lat, lon = EXCLUDED.lon, last_seen = EXCLUDED.last_seen
            """,
            [(r.station_id, r.number, r.name, r.lat, r.lon, seen_at) for r in readings],
        )
        cur.executemany(
            """
            INSERT INTO readings (station_id, observed_at, bikes, docks, in_service)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT DO NOTHING
            """,
            [(r.station_id, r.observed_at, r.bikes, r.docks, r.in_service) for r in readings],
        )
        return cur.rowcount


def log_collection(
    conn: psycopg.Connection,
    started_at: datetime,
    ok: bool,
    received: int = 0,
    rejected: int = 0,
    inserted: int = 0,
    error: str | None = None,
) -> None:
    with conn.transaction():
        conn.execute(
            """
            INSERT INTO collections (started_at, ok, received, rejected, inserted, error)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (started_at, ok, received, rejected, inserted, error),
        )


def stations_now(conn: psycopg.Connection) -> list[dict]:
    """La última lectura de cada estación que sigue existiendo."""
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            """
            SELECT s.id, s.number, s.name, s.lat, s.lon,
                   r.observed_at, r.bikes, r.docks, r.in_service
            FROM stations s
            CROSS JOIN LATERAL (
                SELECT * FROM readings
                WHERE station_id = s.id
                ORDER BY observed_at DESC
                LIMIT 1
            ) r
            WHERE s.last_seen > (SELECT max(last_seen) FROM stations) - interval '1 day'
            ORDER BY s.name
            """
        ).fetchall()


def station_exists(conn: psycopg.Connection, station_id: int) -> bool:
    row = conn.execute("SELECT 1 FROM stations WHERE id = %s", (station_id,)).fetchone()
    return row is not None


def station_week(conn: psycopg.Connection, station_id: int) -> list[dict]:
    """Para cada día de la semana y hora, en qué parte de las lecturas había bici y hueco.

    El día y la hora son los de Zaragoza. No cuentan las lecturas en las que la
    estación estaba fuera de servicio.
    """
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            """
            SELECT extract(isodow FROM local_time)::int AS weekday,
                   extract(hour FROM local_time)::int AS hour,
                   count(DISTINCT local_time::date)::int AS days,
                   avg((bikes > 0)::int)::float AS bike_share,
                   avg((docks > 0)::int)::float AS dock_share,
                   avg(bikes)::float AS mean_bikes
            FROM (
                SELECT observed_at AT TIME ZONE 'Europe/Madrid' AS local_time, bikes, docks
                FROM readings
                WHERE station_id = %s AND in_service
            ) AS r
            GROUP BY 1, 2
            ORDER BY 1, 2
            """,
            (station_id,),
        ).fetchall()


def status(conn: psycopg.Connection) -> dict:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            """
            SELECT (SELECT count(*) FROM stations) AS stations,
                   (SELECT max(last_seen) FROM stations) AS last_collection,
                   (SELECT min(started_at) FROM collections WHERE ok) AS collecting_since,
                   (SELECT count(*) FROM collections
                    WHERE NOT ok AND started_at > now() - interval '1 day') AS failures_last_day,
                   (SELECT min(month) FROM imports) AS imported_from,
                   (SELECT max(month) FROM imports) AS imported_to
            """
        ).fetchone()


def own_collections(conn: psycopg.Connection) -> list[datetime]:
    """Cuándo hemos recogido datos nosotros, en orden."""
    rows = conn.execute("SELECT started_at FROM collections WHERE ok ORDER BY started_at").fetchall()
    return [started_at for (started_at,) in rows]


def imported_months(conn: psycopg.Connection) -> list[date]:
    return [month for (month,) in conn.execute("SELECT month FROM imports").fetchall()]
