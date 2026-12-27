import json
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app import collector, config, source


@pytest.fixture
def fake_source(payload):
    """Un servidor local que hace de Ayuntamiento. Responde lo que haya en `answers`."""
    now = datetime.now(config.TIMEZONE).replace(tzinfo=None, microsecond=0).isoformat()
    for item in payload["result"]:
        item["lastUpdated"] = now
    answers = [(200, json.dumps(payload))]

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            status, body = answers.pop(0) if len(answers) > 1 else answers[0]
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", answers
    server.shutdown()
    server.server_close()


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(source.time, "sleep", lambda seconds: None)


def journal(conn):
    return conn.execute("SELECT ok, received, inserted FROM collections ORDER BY id").fetchall()


def test_collecting_twice_does_not_duplicate(conn, fake_source):
    url, _ = fake_source
    assert collector.collect_once(conn, url)
    assert collector.collect_once(conn, url)
    assert conn.execute("SELECT count(*) FROM readings").fetchone() == (14,)
    assert journal(conn) == [(True, 14, 14), (True, 14, 0)]


def test_a_temporary_failure_is_retried(conn, fake_source):
    url, answers = fake_source
    answers.insert(0, (503, "ocupado"))
    answers.insert(1, (200, "esto no es JSON"))
    assert collector.collect_once(conn, url)
    assert journal(conn) == [(True, 14, 14)]


def test_a_failure_is_written_down_and_saves_nothing(conn, fake_source):
    url, answers = fake_source
    answers[:] = [(500, "")]
    assert not collector.collect_once(conn, url)
    assert conn.execute("SELECT count(*) FROM readings").fetchone() == (0,)
    ok, error = conn.execute("SELECT ok, error FROM collections").fetchone()
    assert not ok
    assert "500" in error
