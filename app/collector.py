"""Recoge los datos cada pocos minutos. Se ejecuta con: python -m app.collector"""

import logging
import signal
import threading
import time
from datetime import UTC, datetime

import psycopg

from app import config, db, source

log = logging.getLogger("collector")


def collect_once(conn: psycopg.Connection, url: str) -> bool:
    """Hace una recogida y la apunta en el diario, haya ido bien o mal."""
    started_at = datetime.now(UTC)
    try:
        payload = source.download(url)
        readings, rejected = source.parse(payload, datetime.now(UTC))
    except source.SourceError as error:
        log.error("Recogida fallida: %s", error)
        db.log_collection(conn, started_at, ok=False, error=str(error))
        return False

    for reason in rejected:
        log.warning("Dato rechazado: %s", reason)
    inserted = db.save_readings(conn, readings, started_at)
    db.log_collection(
        conn, started_at, ok=True, received=len(readings), rejected=len(rejected), inserted=inserted
    )
    log.info("%d estaciones, %d lecturas nuevas", len(readings), inserted)
    return True


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = threading.Event()
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: stop.set())

    while not stop.is_set():
        began = time.monotonic()
        try:
            # Una conexión por recogida: si la base de datos se reinicia,
            # la siguiente vuelta se conecta de nuevo.
            with psycopg.connect(config.DATABASE_URL, connect_timeout=10) as conn:
                db.create_schema(conn)
                collect_once(conn, config.SOURCE_URL)
        except psycopg.Error as error:
            log.error("Problema con la base de datos: %s", error)
        # Descuenta lo que ha tardado, para no ir acumulando retraso.
        stop.wait(max(0, config.COLLECT_EVERY_SECONDS - (time.monotonic() - began)))


if __name__ == "__main__":
    main()
