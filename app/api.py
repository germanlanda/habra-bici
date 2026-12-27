"""La API y la página web. Se ejecuta con: uvicorn app.api:app"""

from collections.abc import Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.staticfiles import StaticFiles
from psycopg_pool import ConnectionPool

from app import config, db


@asynccontextmanager
async def lifespan(app: FastAPI):
    with ConnectionPool(config.DATABASE_URL, min_size=1, max_size=5, open=False) as pool:
        with pool.connection() as conn:
            db.create_schema(conn)
        app.state.pool = pool
        yield


app = FastAPI(title="¿Habrá bici?", lifespan=lifespan)


@app.middleware("http")
async def always_check_for_updates(request: Request, call_next):
    # El navegador puede guardar la página, pero debe preguntar si ha cambiado.
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


def connection(request: Request) -> Iterator[psycopg.Connection]:
    with request.app.state.pool.connection() as conn:
        yield conn


Conn = Annotated[psycopg.Connection, Depends(connection)]


def week_or_404(conn: psycopg.Connection, station_id: int) -> list[dict]:
    if not db.station_exists(conn, station_id):
        raise HTTPException(404, f"No existe la estación {station_id}")
    week = db.station_week(conn, station_id)
    for slot in week:
        slot["enough_data"] = slot["days"] >= config.MIN_DAYS
    return week


@app.get("/api/stations")
def stations(conn: Conn) -> list[dict]:
    """Todas las estaciones con su última lectura."""
    return db.stations_now(conn)


@app.get("/api/stations/{station_id}/week")
def station_week(station_id: int, conn: Conn) -> list[dict]:
    """Lo habitual en una estación, por día de la semana (1 = lunes) y hora."""
    return week_or_404(conn, station_id)


@app.get("/api/trip")
def trip(
    conn: Conn,
    origin: int,
    destination: int,
    weekday: Annotated[int, Query(ge=1, le=7)],
    hour: Annotated[int, Query(ge=0, le=23)],
) -> dict:
    """¿Suele haber bici en el origen y hueco en el destino a esa hora?"""

    def slot(station_id: int, field: str) -> dict:
        for row in week_or_404(conn, station_id):
            if (row["weekday"], row["hour"]) == (weekday, hour):
                share = row[field] if row["enough_data"] else None
                return {"share": share, "days": row["days"]}
        return {"share": None, "days": 0}

    return {
        "bike_at_origin": slot(origin, "bike_share"),
        "dock_at_destination": slot(destination, "dock_share"),
        "min_days": config.MIN_DAYS,
    }


@app.get("/api/status")
def status(conn: Conn) -> dict:
    """Si los datos están al día. Sirve para vigilar el recolector."""
    result = db.status(conn)
    last = result["last_collection"]
    limit = timedelta(seconds=3 * config.COLLECT_EVERY_SECONDS)
    result["up_to_date"] = last is not None and datetime.now(UTC) - last < limit
    result["demo"] = config.DEMO
    return result


@app.get("/api/health")
def health(conn: Conn) -> dict:
    """Si la API y la base de datos responden. Lo usa Docker."""
    conn.execute("SELECT 1")
    return {"ok": True}


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
