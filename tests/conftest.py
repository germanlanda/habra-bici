import json
import os
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest

os.environ.setdefault("DATABASE_URL", "postgresql://bici:bici@localhost:5432/bici_test")

from app import config, db  # noqa: E402

FETCHED_AT = datetime(2026, 12, 26, 18, 42, tzinfo=UTC)  # 19:42 en Zaragoza


@pytest.fixture
def payload():
    """Respuesta real de la fuente, con 14 estaciones."""
    path = Path(__file__).parent.parent / "app" / "demo_stations.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def conn():
    """Una base de datos vacía. Borra las tablas, así que exige que sea de pruebas."""
    with psycopg.connect(config.DATABASE_URL, autocommit=True) as connection:
        assert connection.info.dbname.endswith("_test"), "Usa una base de datos acabada en _test"
        connection.execute("DROP TABLE IF EXISTS readings, stations, collections, imports")
        db.create_schema(connection)
        yield connection
