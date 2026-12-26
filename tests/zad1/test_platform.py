"""Działająca platforma: symulator w kontenerze zasila bazę. Testy tylko czytają dane."""

from __future__ import annotations

import os
import time

import psycopg
import pytest

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def connection(postgres_dsn):
    with psycopg.connect(postgres_dsn, autocommit=True, connect_timeout=5) as conn:
        yield conn


def test_tables_are_filled(connection):
    assert connection.execute("SELECT count(*) FROM customers").fetchone()[0] >= 50
    assert connection.execute("SELECT count(*) FROM parts").fetchone()[0] >= 100
    assert connection.execute("SELECT count(*) FROM orders").fetchone()[0] >= 150


def test_new_orders_keep_coming(connection):
    # Średnio co piąte zdarzenie to nowe zamówienie, więc 45 zdarzeń to bezpieczny zapas.
    limit = 45 * float(os.environ.get("SIMULATION_INTERVAL_SECONDS") or 2)
    query = "SELECT max(order_id) FROM orders"
    first, deadline = connection.execute(query).fetchone(), time.monotonic() + limit
    while connection.execute(query).fetchone() <= first:
        assert time.monotonic() < deadline, f"przez {limit:.0f} s nie przybyło zamówień"
        time.sleep(0.5)


def test_data_is_consistent(connection):
    assert connection.execute("SELECT count(*) FROM parts WHERE stock_quantity < 0 OR price <= 0").fetchone() == (0,)
    orphans = connection.execute(
        "SELECT count(*) FROM orders LEFT JOIN customers USING (customer_id) LEFT JOIN parts USING (part_id) "
        "WHERE customers.customer_id IS NULL OR parts.part_id IS NULL"
    ).fetchone()
    assert orphans == (0,)
