"""Symulator hurtowni: importuje dane z CSV, a potem bez końca wykonuje zdarzenia sprzedażowe."""

from __future__ import annotations

import faulthandler
import logging
import os
import signal
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from random import Random
from threading import Event

import psycopg

from simulator.config import Config, ConfigError, load_config
from simulator.csv_schema import CsvSchemaError, Table, read_tables
from simulator.loader import ImportFailedError, import_tables
from simulator.simulation import SimulationError, check_tables, run_event

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
MAX_FAILURES = 10
MAX_RETRY_DELAY_SECONDS = 10
HANG_TIMEOUT_SECONDS = 60

logger = logging.getLogger("simulator")


class DatabaseUnavailableError(RuntimeError):
    """Baza nie odpowiada mimo kolejnych prób."""


@contextmanager
def exit_when_hung() -> Iterator[None]:
    """Kończy proces, gdy operacja na bazie utknie, żeby Docker uruchomił go od nowa.

    Limity w połączeniu tu nie wystarczą: zamrożony serwer ich nie pilnuje, a sieć nadal wygląda na sprawną.
    Przerwaną transakcję wycofa baza.
    """
    faulthandler.dump_traceback_later(HANG_TIMEOUT_SECONDS, exit=True)
    try:
        yield
    finally:
        faulthandler.cancel_dump_traceback_later()


def mark_healthy(config: Config) -> None:
    """Zapisuje, do kiedy symulator uchodzi za sprawny. Healthcheck porównuje to z bieżącym czasem."""
    config.health_file.write_text(str(int(time.time() + 3 * config.interval_seconds + 10)), encoding="utf-8")


def run(config: Config, tables: list[Table], rng: Random, stop: Event) -> None:
    """Działa do ustawienia stop. Po utracie połączenia próbuje ponownie, a po serii porażek zgłasza błąd."""
    config.health_file.unlink(missing_ok=True)
    failures = 0
    while not stop.is_set():
        try:
            with psycopg.connect(config.dsn, autocommit=True) as connection:
                with exit_when_hung():
                    imported = import_tables(connection, tables)
                if imported:
                    logger.info("zaimportowano: %s", ", ".join(f"{t.name} ({len(t.rows)})" for t in tables))
                else:
                    logger.info("tabele już istnieją, symulacja kontynuuje od bieżącego stanu bazy")
                while not stop.is_set():
                    with exit_when_hung():
                        description = run_event(connection, rng)
                    logger.info(description)
                    # Dopiero udane zdarzenie kończy serię porażek. Samo połączenie nie dowodzi, że baza działa.
                    failures = 0
                    mark_healthy(config)
                    stop.wait(config.interval_seconds)
        except psycopg.OperationalError as error:
            failures += 1
            if failures == MAX_FAILURES:
                raise DatabaseUnavailableError(f"baza nie odpowiada po {failures} próbach: {error}") from error
            delay = min(2 ** (failures - 1), MAX_RETRY_DELAY_SECONDS)
            logger.warning("problem z bazą (%d/%d), kolejna próba za %d s: %s", failures, MAX_FAILURES, delay, error)
            stop.wait(delay)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    stop = Event()
    for signal_number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signal_number, lambda *_: stop.set())
    try:
        config, tables = load_config(os.environ), read_tables(DATA_DIR)
        check_tables(tables)
        run(config, tables, Random(), stop)
    except (ConfigError, CsvSchemaError, ImportFailedError, SimulationError, DatabaseUnavailableError) as error:
        logger.error("%s", error)
        return 1
    logger.info("symulator zatrzymany")
    return 0


if __name__ == "__main__":
    sys.exit(main())
