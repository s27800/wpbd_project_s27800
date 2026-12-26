"""Import do prawdziwej bazy PostgreSQL. Każdy test dostaje własną, pustą bazę."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

from simulator.csv_schema import read_tables
from simulator.loader import ImportFailedError, import_tables

pytestmark = pytest.mark.integration

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture
def connection(empty_database):
    with psycopg.connect(empty_database, autocommit=True, connect_timeout=5) as conn:
        yield conn


@pytest.fixture(scope="module")
def project_tables():
    return read_tables(DATA_DIR)


def tables_from(directory: Path, **files: str):
    for name, content in files.items():
        (directory / f"{name}.csv").write_text(content, encoding="utf-8")
    return read_tables(directory)


def table_names(connection) -> list[str]:
    rows = connection.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1")
    return [name for (name,) in rows]


def test_database_contains_exactly_the_csv_rows(connection, project_tables):
    assert import_tables(connection, project_tables) is True
    assert table_names(connection) == ["customers", "orders", "parts"]
    for table in project_tables:
        assert tuple(connection.execute(f"SELECT * FROM {table.name} ORDER BY 1")) == table.rows


def test_database_structure(connection, project_tables):
    import_tables(connection, project_tables)
    types = dict(connection.execute(
        "SELECT table_name || '.' || column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = 'public'"
    ).fetchall())
    assert types["parts.price"] == types["orders.unit_price"] == "numeric"
    assert types["orders.order_timestamp"] == "timestamp with time zone"
    assert types["orders.customer_id"] == types["parts.stock_quantity"] == "bigint"
    assert types["parts.part_number"] == "text"
    constraints = connection.execute(
        "SELECT conrelid::regclass::text, pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE connamespace = 'public'::regnamespace ORDER BY 1, 2"
    ).fetchall()
    assert constraints == [
        ("customers", "PRIMARY KEY (customer_id)"),
        ("orders", "FOREIGN KEY (customer_id) REFERENCES customers(customer_id)"),
        ("orders", "FOREIGN KEY (part_id) REFERENCES parts(part_id)"),
        ("orders", "PRIMARY KEY (order_id)"),
        ("parts", "PRIMARY KEY (part_id)"),
    ]


def test_import_is_visible_to_other_connections(empty_database, project_tables):
    # Połączenie bez autocommit: import musi sam zatwierdzić swoją transakcję.
    with psycopg.connect(empty_database) as first, psycopg.connect(empty_database) as second:
        import_tables(first, project_tables)
        assert second.execute("SELECT count(*) FROM orders").fetchone() == (200,)


def test_new_row_gets_the_next_number(connection, project_tables):
    import_tables(connection, project_tables)
    order_id = connection.execute(
        "INSERT INTO orders (customer_id, part_id, quantity, unit_price, status, order_timestamp) "
        "VALUES (1, 1, 1, 9.99, 'new', now()) RETURNING order_id"
    ).fetchone()
    assert order_id == (201,)


def test_second_import_changes_nothing(connection, project_tables):
    import_tables(connection, project_tables)
    connection.execute("DELETE FROM orders WHERE order_id = 1")
    connection.execute("UPDATE parts SET price = 1.23 WHERE part_id = 1")
    assert import_tables(connection, project_tables) is False
    assert connection.execute("SELECT count(*), min(order_id) FROM orders").fetchone() == (199, 2)
    assert connection.execute("SELECT price FROM parts WHERE part_id = 1").fetchone() == (Decimal("1.23"),)


def test_failed_import_leaves_no_tables(connection, tmp_path):
    # Tabela a powstaje i wypełnia się poprawnie, dopiero b wskazuje na nieistniejący wiersz.
    tables = tables_from(tmp_path, a="a_id\n1\n", b="b_id,a_id\n1,1\n2,99\n")
    with pytest.raises(ImportFailedError, match=r"nie udało się wczytać b\.csv"):
        import_tables(connection, tables)
    assert table_names(connection) == []


def test_partial_set_of_tables_is_an_error(connection, project_tables):
    connection.execute("CREATE TABLE parts (part_id BIGINT)")
    with pytest.raises(ImportFailedError, match="w bazie są tabele: parts, ale brakuje: customers, orders"):
        import_tables(connection, project_tables)
    assert table_names(connection) == ["parts"]


@pytest.mark.parametrize("change", [
    "ALTER TABLE parts DROP COLUMN price",
    "ALTER TABLE parts RENAME COLUMN price TO cost",
    "ALTER TABLE parts ALTER COLUMN price TYPE TEXT",
])
def test_different_structure_is_an_error(connection, project_tables, change):
    import_tables(connection, project_tables)
    connection.execute(change)
    with pytest.raises(ImportFailedError, match=r"tabela parts .* różnice w kolumnach: .*price"):
        import_tables(connection, project_tables)


def test_unrelated_table_does_not_block_import(connection, project_tables):
    connection.execute("CREATE TABLE notes (id BIGINT)")
    assert import_tables(connection, project_tables) is True


def test_null_values_and_text_key(connection, tmp_path):
    tables = tables_from(tmp_path, items='item_id,size,note\nA1,,"tab\t, ukośnik \\ i ""cudzysłów"""\nA2,5,\n')
    import_tables(connection, tables)
    assert connection.execute("SELECT * FROM items ORDER BY 1").fetchall() == [
        ("A1", None, 'tab\t, ukośnik \\ i "cudzysłów"'), ("A2", 5, None),
    ]


def test_numbering_starts_at_one_after_negative_keys(connection, tmp_path):
    import_tables(connection, tables_from(tmp_path, items="item_id,name\n-5,a\n"))
    assert connection.execute("INSERT INTO items (name) VALUES ('b') RETURNING item_id").fetchone() == (1,)
