"""Konfiguracja działającej bazy, od której zależą symulator i Debezium."""

from __future__ import annotations

import uuid

import psycopg
import pytest

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def connection(postgres_dsn):
    with psycopg.connect(postgres_dsn, autocommit=True, connect_timeout=5) as conn:
        yield conn


def show(connection, setting: str) -> str:
    return connection.execute("SELECT current_setting(%s)", [setting]).fetchone()[0]


def test_connects_to_project_server(connection):
    # Na hoście mogą działać inne serwery PostgreSQL, więc sprawdzamy, czy to na pewno ten.
    assert connection.info.server_version // 10000 == 15


@pytest.mark.parametrize(("setting", "expected"), [
    ("wal_level", "logical"),
    ("max_wal_senders", "10"),
    ("max_replication_slots", "10"),
    ("server_encoding", "UTF8"),
    ("TimeZone", "UTC"),
])
def test_server_settings(connection, setting, expected):
    assert show(connection, setting) == expected


def test_logical_replication_slot_can_be_created(connection):
    # pgoutput to wtyczka, której użyje Debezium. Slot tymczasowy znika po rozłączeniu.
    name = f"test_{uuid.uuid4().hex}"
    slot = connection.execute(
        "SELECT slot_name FROM pg_create_logical_replication_slot(%s, 'pgoutput', true)", [name]
    ).fetchone()
    assert slot == (name,)
