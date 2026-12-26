"""Pętla symulatora: start, ponowny start, utrata połączenia i zatrzymanie."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from random import Random
from threading import Event

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from simulator import main
from simulator.config import Config
from simulator.csv_schema import read_tables

TABLES = read_tables(Path(__file__).resolve().parents[2] / "data")


class StopAfter(Event):
    """Zamiast czekać, zapisuje długość przerw i po zadanej ich liczbie zatrzymuje symulator."""

    def __init__(self, pauses: int, on_pause=None):
        super().__init__()
        self.limit, self.on_pause, self.pauses = pauses, on_pause, []

    def wait(self, timeout=None):
        self.pauses.append(timeout)
        if self.on_pause:
            self.on_pause(len(self.pauses))
        if len(self.pauses) >= self.limit:
            self.set()
        return self.is_set()


@pytest.fixture
def config(tmp_path):
    # Port 1 na tym komputerze: połączenie zawsze odrzucone.
    return Config("host=127.0.0.1 port=1 user=x dbname=x", 2, tmp_path / "healthy_until")


def test_gives_up_after_limited_attempts(config, monkeypatch):
    def refuse(*args, **kwargs):
        raise psycopg.OperationalError("connection refused")

    monkeypatch.setattr(psycopg, "connect", refuse)
    config.health_file.write_text("9999999999", encoding="utf-8")
    stop = StopAfter(100)
    with pytest.raises(main.DatabaseUnavailableError, match="po 10 próbach: connection refused"):
        main.run(config, TABLES, Random(1), stop)
    assert stop.pauses == [1, 2, 4, 8, 10, 10, 10, 10, 10]
    # Plik z poprzedniego uruchomienia nie może udawać, że symulator działa.
    assert not config.health_file.exists()


def test_stop_interrupts_waiting_for_database(config, monkeypatch):
    def refuse(*args, **kwargs):
        raise psycopg.OperationalError("connection refused")

    monkeypatch.setattr(psycopg, "connect", refuse)
    main.run(config, TABLES, Random(1), StopAfter(2))


def test_configuration_error_ends_with_code_one(monkeypatch, caplog):
    monkeypatch.setattr(main.signal, "signal", lambda *args: None)
    monkeypatch.setattr(main.os, "environ", {})
    assert main.main() == 1
    assert "brak zmiennej środowiskowej" in caplog.text


def test_hung_operation_ends_the_process():
    # Osobny proces, bo zabezpieczenie kończy go natychmiast.
    code = (
        "import time; from simulator import main; main.HANG_TIMEOUT_SECONDS = 0.5\n"
        "with main.exit_when_hung(): pass\n"
        "time.sleep(1); print('po udanej operacji', flush=True)\n"
        "with main.exit_when_hung(): time.sleep(30)\n"
    )
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=root, capture_output=True, timeout=20)
    assert result.returncode == 1
    assert "po udanej operacji" in result.stdout.decode("utf-8")


@pytest.mark.integration
def test_foreign_lock_is_retried(config, empty_database, caplog):
    """Otwarta transakcja innego programu nie może zatrzymać symulatora na zawsze."""
    with psycopg.connect(empty_database) as blocker:
        def block_then_release(pause: int) -> None:
            if pause == 1:
                blocker.execute("LOCK TABLE orders, parts IN EXCLUSIVE MODE")
            else:
                blocker.rollback()

        dsn = make_conninfo(empty_database, options="-c lock_timeout=500ms")
        stop = StopAfter(3, block_then_release)
        main.run(Config(dsn, 2, config.health_file), TABLES, Random(1), stop)
    assert stop.pauses == [2, 1, 2]
    assert "problem z bazą (1/10)" in caplog.text


@pytest.mark.integration
def test_import_then_events_then_restart(config, empty_database):
    config = Config(empty_database, 2, config.health_file)
    first = StopAfter(5)
    main.run(config, TABLES, Random(1), first)
    assert first.pauses == [2] * 5
    assert time.time() < int(config.health_file.read_text(encoding="utf-8")) <= time.time() + 16

    with psycopg.connect(empty_database, autocommit=True) as connection:
        connection.execute("DELETE FROM orders WHERE order_id = 1")
        before = connection.execute("SELECT count(*) FROM orders").fetchone()[0]
        main.run(config, TABLES, Random(2), StopAfter(1))
        after = connection.execute("SELECT count(*) FROM orders").fetchone()[0]
        assert abs(after - before) <= 1
        assert connection.execute("SELECT count(*) FROM orders WHERE order_id = 1").fetchone() == (0,)


@pytest.mark.integration
def test_reconnects_after_connection_loss(config, empty_database, caplog):
    def drop_connections(pause: int) -> None:
        if pause in (2, 5):
            with psycopg.connect(empty_database, autocommit=True) as connection:
                connection.execute(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = current_database() AND pid <> pg_backend_pid()"
                )

    stop = StopAfter(7, drop_connections)
    main.run(Config(empty_database, 2, config.health_file), TABLES, Random(1), stop)
    # Po każdym zerwaniu ponowienie następuje po sekundzie: udane zdarzenie zeruje licznik porażek.
    assert stop.pauses == [2, 2, 1, 2, 2, 1, 2]
    assert "problem z bazą (1/10)" in caplog.text
