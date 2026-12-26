"""Zdarzenia symulacji na prawdziwej bazie PostgreSQL. Każdy test dostaje własną, wypełnioną z CSV."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from random import Random

import psycopg
import pytest
from psycopg.rows import namedtuple_row

from simulator import simulation
from simulator.csv_schema import read_tables
from simulator.loader import advance_identity, import_tables

pytestmark = pytest.mark.integration

TABLES = read_tables(Path(__file__).resolve().parents[2] / "data")


@pytest.fixture
def connection(empty_database):
    with psycopg.connect(empty_database, autocommit=True, connect_timeout=5) as conn:
        import_tables(conn, TABLES)
        yield conn


def snapshot(connection) -> tuple[dict, dict]:
    cursor = connection.cursor(row_factory=namedtuple_row)
    orders = {row.order_id: row for row in cursor.execute("SELECT * FROM orders")}
    parts = {row.part_id: row for row in cursor.execute("SELECT * FROM parts")}
    return orders, parts


def changed(before: dict, after: dict) -> list[tuple]:
    return [(before[key], after[key]) for key in before.keys() & after.keys() if before[key] != after[key]]


def check_event(before: tuple[dict, dict], after: tuple[dict, dict]) -> str:
    """Rozpoznaje zdarzenie po samych zmianach w bazie i sprawdza, czy jest dozwolone."""
    (orders, parts), (new_orders, new_parts) = before, after
    added = [new_orders[key] for key in new_orders.keys() - orders.keys()]
    removed = [orders[key] for key in orders.keys() - new_orders.keys()]
    order_changes, part_changes = changed(orders, new_orders), changed(parts, new_parts)
    assert len(added) + len(removed) + len(order_changes) <= 1
    assert len(part_changes) <= 1
    assert parts.keys() == new_parts.keys()
    assert all(part.stock_quantity >= 0 for part in new_parts.values())

    if added:
        order, (old, new) = added[0], part_changes[0]
        assert (order.part_id, order.status, order.unit_price) == (old.part_id, "new", old.price)
        assert order.order_id > max(orders)
        assert order.quantity > 0
        assert new == old._replace(stock_quantity=old.stock_quantity - order.quantity)
        return "create"
    if removed:
        assert removed[0].status == "cancelled"
        assert not part_changes
        return "delete"
    if order_changes:
        old, new = order_changes[0]
        assert new == old._replace(status=new.status)
        if new.status == "cancelled":
            assert old.status in {"new", "paid"}
            (old_part, new_part), = part_changes
            assert old_part.part_id == old.part_id
            assert new_part == old_part._replace(stock_quantity=old_part.stock_quantity + old.quantity)
            return "cancel"
        assert (old.status, new.status) in {("new", "paid"), ("paid", "shipped"), ("shipped", "delivered")}
        assert not part_changes
        return "advance"
    (old, new), = part_changes  # zdarzenie bez żadnej zmiany w bazie też jest błędem
    if new.price != old.price:
        assert new == old._replace(price=new.price)
        assert abs(new.price - old.price) <= old.price * Decimal("0.05") + Decimal("0.005")
        assert new.price.as_tuple().exponent == -2
        return "price"
    assert new == old._replace(stock_quantity=new.stock_quantity)
    assert old.stock_quantity < 10 < new.stock_quantity
    return "delivery"


def test_every_event_is_valid_and_mix_matches_plan(connection):
    rng, kinds, state = Random(1), Counter(), snapshot(connection)
    events = 600
    for _ in range(events):
        simulation.run_event(connection, rng)
        after = snapshot(connection)
        kinds[check_event(state, after)] += 1
        state = after
    expected = {"create": 22, "advance": 60, "cancel": 5, "price": 5, "delivery": 5, "delete": 3}
    assert kinds.keys() == expected.keys()
    for kind, percent in expected.items():
        assert kinds[kind] / events * 100 == pytest.approx(percent, abs=5), kind


def test_new_order_has_current_utc_time(connection):
    simulation.create_order(connection, Random(1))
    timestamp, = connection.execute("SELECT order_timestamp FROM orders ORDER BY order_id DESC LIMIT 1").fetchone()
    assert abs(datetime.now(UTC) - timestamp) < timedelta(minutes=1)


def test_only_the_picked_row_is_locked(connection, empty_database):
    class PicksLast(Random):
        def randrange(self, count):
            return count - 1

    query = "SELECT part_id FROM parts"
    connection.execute("SET lock_timeout = '1s'")
    with psycopg.connect(empty_database) as other:
        other.execute("SELECT 1 FROM parts WHERE part_id < 100 FOR UPDATE")
        assert simulation.pick_row(connection, PicksLast(), query) == (100,)
    with psycopg.connect(empty_database) as other, connection.transaction(force_rollback=True):
        simulation.pick_row(connection, PicksLast(), query)
        with pytest.raises(psycopg.errors.LockNotAvailable):
            other.execute("SELECT 1 FROM parts WHERE part_id = 100 FOR UPDATE NOWAIT")


def test_order_never_exceeds_stock(connection):
    connection.execute("UPDATE parts SET stock_quantity = CASE WHEN part_id <= 5 THEN 1 ELSE 0 END")
    rng = Random(1)
    results = [simulation.create_order(connection, rng) for _ in range(6)]
    assert all(results[:5])
    assert results[5] is None
    assert connection.execute("SELECT min(stock_quantity), max(stock_quantity) FROM parts").fetchone() == (0, 0)


def test_impossible_event_is_replaced(connection):
    # Bez zamówień, klientów i niskich stanów zostaje tylko zmiana ceny.
    connection.execute("TRUNCATE orders, customers")
    connection.execute("UPDATE parts SET stock_quantity = 100")
    rng = Random(1)
    for _ in range(20):
        assert simulation.run_event(connection, rng).startswith("zmiana ceny")


def test_no_possible_event_is_an_error(connection):
    connection.execute("TRUNCATE orders, customers, parts")
    with pytest.raises(simulation.SimulationError, match="żadne zdarzenie"):
        simulation.run_event(connection, Random(1))


def test_price_stays_positive(connection):
    connection.execute("UPDATE parts SET price = 0.01")
    rng = Random(1)
    assert [simulation.change_price(connection, rng) for _ in range(20)] == [None] * 20


def test_same_seed_repeats_the_same_events(connection):
    def run(seed: int) -> list[str]:
        with connection.transaction(force_rollback=True):
            descriptions = [simulation.run_event(connection, Random(seed + i)) for i in range(40)]
        advance_identity(connection, TABLES[-1])  # wycofanie transakcji nie cofa licznika
        return descriptions

    assert run(1) == run(1) != run(1000)


def test_connection_lost_in_the_middle_changes_nothing(connection, empty_database, monkeypatch):
    # Baza zrywa połączenie przy zmianie stanu magazynowego, czyli już po dodaniu zamówienia.
    connection.execute("""
        CREATE FUNCTION drop_connection() RETURNS trigger LANGUAGE plpgsql AS
        $$ BEGIN PERFORM pg_terminate_backend(pg_backend_pid()); RETURN NEW; END $$
    """)
    connection.execute("CREATE TRIGGER crash BEFORE UPDATE ON parts FOR EACH ROW EXECUTE FUNCTION drop_connection()")
    monkeypatch.setattr(simulation, "EVENT_WEIGHTS", {simulation.create_order: 1})
    before = snapshot(connection)
    with pytest.raises(psycopg.OperationalError), psycopg.connect(empty_database, autocommit=True) as doomed:
        simulation.run_event(doomed, Random(1))
    assert snapshot(connection) == before


def test_event_is_visible_to_other_connections(connection, empty_database):
    # Połączenie bez autocommit: zdarzenie musi samo zatwierdzić swoją transakcję.
    before = snapshot(connection)
    with psycopg.connect(empty_database) as other:
        simulation.run_event(other, Random(1))
        assert snapshot(connection) != before
