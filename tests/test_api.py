from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import db, demo
from app.api import app
from app.source import Reading


def reading(station_id, when, bikes, docks=5, in_service=True):
    return Reading(
        station_id, station_id, f"Estación {station_id}", 41.65, -0.88, when, bikes, docks, in_service
    )


@pytest.fixture
def client(conn):
    with TestClient(app) as test_client:
        yield test_client


# Lunes 7 de diciembre de 2026, 8:00 en Zaragoza.
MONDAY_8 = datetime(2026, 12, 7, 7, 0, tzinfo=UTC)


def save(conn, readings):
    db.save_readings(conn, readings, datetime.now(UTC))


def test_empty_database(client):
    assert client.get("/api/health").json() == {"ok": True}
    assert client.get("/api/stations").json() == []
    assert client.get("/api/status").json()["up_to_date"] is False


def test_stations_show_the_last_reading(conn, client):
    save(conn, [reading(1, MONDAY_8, 3), reading(1, MONDAY_8 + timedelta(hours=1), 7)])
    (station,) = client.get("/api/stations").json()
    assert station["bikes"] == 7
    assert client.get("/api/status").json()["up_to_date"] is True


def test_removed_stations_disappear(conn, client):
    db.save_readings(conn, [reading(1, MONDAY_8, 3)], datetime.now(UTC) - timedelta(days=2))
    save(conn, [reading(2, MONDAY_8, 3)])
    assert [s["id"] for s in client.get("/api/stations").json()] == [2]


def test_week_uses_zaragoza_time_and_skips_out_of_service(conn, client):
    save(
        conn,
        [
            reading(1, MONDAY_8, 0),
            reading(1, MONDAY_8 + timedelta(minutes=30), 4),
            reading(1, MONDAY_8 + timedelta(minutes=45), 0, in_service=False),
            # En julio las 6:00 UTC también son las 8:00: mismo hueco de la tabla.
            reading(1, datetime(2026, 7, 6, 6, 0, tzinfo=UTC), 4),
        ],
    )
    (slot,) = client.get("/api/stations/1/week").json()
    assert (slot["weekday"], slot["hour"], slot["days"]) == (1, 8, 2)
    assert slot["bike_share"] == pytest.approx(2 / 3)
    assert slot["enough_data"] is False


def test_trip(conn, client):
    weeks = [MONDAY_8 - timedelta(weeks=n) for n in range(4)]
    save(conn, [reading(1, day, bikes) for day, bikes in zip(weeks, [0, 1, 2, 3], strict=True)])
    save(conn, [reading(2, day, 9, docks=0) for day in weeks[:2]])
    question = {"origin": 1, "destination": 2, "weekday": 1, "hour": 8}
    answer = client.get("/api/trip", params=question).json()
    assert answer["bike_at_origin"] == {"share": 0.75, "days": 4}
    # Con dos días no se da un porcentaje.
    assert answer["dock_at_destination"] == {"share": None, "days": 2}
    # A otra hora no hay ninguna lectura.
    other = client.get("/api/trip", params=question | {"hour": 9}).json()
    assert other["bike_at_origin"] == {"share": None, "days": 0}


def test_wrong_questions(conn, client):
    save(conn, [reading(1, MONDAY_8, 3)])
    assert client.get("/api/stations/99/week").status_code == 404
    question = {"origin": 1, "destination": 1, "weekday": 8, "hour": 8}
    assert client.get("/api/trip", params=question).status_code == 422


def test_the_page_is_served(client):
    page = client.get("/")
    assert "¿Habrá bici?" in page.text
    assert page.headers["Cache-Control"] == "no-cache"


def test_demo_history_is_possible():
    history = demo.invented_history(datetime.now(UTC))
    assert len(history) == 14 * (28 * 24 * 4 + 1)
    assert all(r.bikes >= 0 and r.docks >= 0 for r in history)
