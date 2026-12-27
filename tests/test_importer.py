import json
import threading
from datetime import UTC, date, datetime, timedelta
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app import db, importer

START = datetime(2026, 11, 1, tzinfo=UTC)
NOVEMBER = date(2026, 11, 1)


def at(minutes):
    return START + timedelta(minutes=minutes)


def change(station, minutes, bikes, free=5, renting=True):
    return {
        "tag": "bizi",
        "id": f"cb-{station}",
        "nuid": str(station),
        "name": f"{station + 100}-Estación {station}",
        "latitude": 41.65,
        "longitude": -0.88,
        "bikes": bikes,
        "free": free,
        "extra": json.dumps({"renting": renting}),
        "timestamp": at(minutes).replace(tzinfo=None),
    }


def write(path, changes):
    schema = pa.schema(
        [(name, pa.string()) for name in ("tag", "id", "nuid", "name")]
        + [("latitude", pa.float64()), ("longitude", pa.float64())]
        + [("bikes", pa.int32()), ("free", pa.int32())]
        + [("extra", pa.string()), ("timestamp", pa.timestamp("us"))]
    )
    pq.write_table(pa.Table.from_pylist(changes, schema=schema), path)
    return path


def saved(conn, station):
    rows = conn.execute(
        "SELECT observed_at, bikes, in_service FROM readings WHERE station_id = %s ORDER BY 1",
        (station,),
    ).fetchall()
    return [(int((when - START).total_seconds() / 60), bikes, ok) for when, bikes, ok in rows]


def test_changes_become_regular_readings(conn, tmp_path):
    # La 1 cambia dos veces seguidas y luego nada; la 2 marca que se seguía recogiendo.
    changes = [change(1, 3, 4), change(1, 4, 0), change(1, 21, 2)]
    changes += [change(2, minute, minute % 3) for minute in range(0, 31, 10)]
    path = write(tmp_path / "m.parquet", changes)
    added = importer.import_month(conn, path, NOVEMBER)
    # Antes del minuto 3 no se sabe cómo estaba, así que no se inventa.
    assert saved(conn, 1) == [
        (5, 0, True), (10, 0, True), (15, 0, True), (20, 0, True), (25, 2, True),
    ]  # fmt: skip
    assert added == len(saved(conn, 1)) + len(saved(conn, 2))
    assert conn.execute("SELECT number, name FROM stations WHERE id = 1").fetchone() == (
        101,
        "Estación 1",
    )


def test_long_silences_are_not_filled(conn, tmp_path):
    changes = [change(1, 0, 1), change(1, 10, 2), change(1, 100, 3), change(1, 110, 4)]
    importer.import_month(conn, write(tmp_path / "m.parquet", changes), NOVEMBER)
    assert [minute for minute, *_ in saved(conn, 1)] == [0, 5, 100, 105]


def test_own_readings_are_not_duplicated(conn, tmp_path):
    db.log_collection(conn, at(12), ok=True)
    db.log_collection(conn, at(25), ok=False)  # una recogida fallida no cuenta
    changes = [change(1, minute, minute % 7) for minute in range(0, 41, 4)]
    importer.import_month(conn, write(tmp_path / "m.parquet", changes), NOVEMBER)
    assert [minute for minute, *_ in saved(conn, 1)] == [0, 5, 20, 25, 30, 35]


def test_out_of_service_and_split_stations(conn, tmp_path):
    split = change(1, 10, 3) | {"id": "otro"}
    changes = [change(1, 0, 2, renting=False), change(1, 5, 0, free=0), change(1, 15, 1), split]
    importer.import_month(conn, write(tmp_path / "m.parquet", changes), NOVEMBER)
    assert saved(conn, 1) == [(0, 2, False), (5, 0, False), (10, 3, True)]


@pytest.fixture
def citybikes(tmp_path):
    """Un servidor local que hace de CityBikes, con dos meses publicados."""
    folder = tmp_path / "2026"
    folder.mkdir()
    names = ["202610-bizi-stats.parquet", "202611-bizi-stats.parquet", "202611-bicing-stats.parquet"]
    for name in names:
        write(folder / name, [change(1, minute, 1) for minute in range(0, 21, 10)])
    (folder / "index.html").write_text(json.dumps([{"name": name} for name in names]))
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=tmp_path))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def test_downloads_the_last_months_only_once(conn, citybikes, capsys):
    assert [f.month for f in importer.available_months(citybikes)] == [date(2026, 10, 1), NOVEMBER]
    importer.run(conn, citybikes, months=1)
    importer.run(conn, citybikes, months=1)
    assert db.imported_months(conn) == [NOVEMBER]
    assert len(saved(conn, 1)) == 4
    assert "ya estaba importado" in capsys.readouterr().out
    assert db.status(conn)["imported_from"] == NOVEMBER


def test_december_ends_in_january():
    assert importer.next_month(date(2026, 12, 1)) == date(2027, 1, 1)
    assert importer.next_month(date(2026, 1, 1)) == date(2026, 2, 1)
