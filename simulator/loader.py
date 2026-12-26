"""Jednorazowy import tabel z CSV do PostgreSQL. Powtórzony na wypełnionej bazie niczego nie zmienia."""

from __future__ import annotations

import psycopg
from psycopg import sql

from simulator.csv_schema import SqlType, Table, create_table_statement

# Nazwy typów, których używa information_schema.
DATABASE_TYPES = {
    SqlType.BIGINT: "bigint",
    SqlType.NUMERIC: "numeric",
    SqlType.TIMESTAMPTZ: "timestamp with time zone",
    SqlType.TEXT: "text",
}

Structure = dict[str, str]  # kolumna -> typ


class ImportFailedError(RuntimeError):
    """Baza lub dane, przy których import nie może się udać."""


def expected_structure(table: Table) -> Structure:
    return {column.name: DATABASE_TYPES[column.sql_type] for column in table.columns}


def existing_structures(connection: psycopg.Connection, names: list[str]) -> dict[str, Structure]:
    """Kolumny tych spośród podanych tabel, które już są w bazie."""
    rows = connection.execute(
        """
        SELECT table_name, column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name = ANY(%s)
        ORDER BY table_name, ordinal_position
        """,
        [names],
    )
    structures: dict[str, Structure] = {}
    for table, column, data_type in rows:
        structures.setdefault(table, {})[column] = data_type
    return structures


def is_already_imported(connection: psycopg.Connection, tables: list[Table]) -> bool:
    """Niepełny lub niezgodny zestaw tabel jest błędem, bo nie wiadomo, skąd się wziął."""
    existing = existing_structures(connection, [table.name for table in tables])
    if not existing:
        return False
    if missing := [table.name for table in tables if table.name not in existing]:
        raise ImportFailedError(f"w bazie są tabele: {', '.join(existing)}, ale brakuje: {', '.join(missing)}")
    for table in tables:
        expected, actual = expected_structure(table), existing[table.name]
        if expected != actual:
            different = sorted(c for c in expected.keys() | actual.keys() if expected.get(c) != actual.get(c))
            raise ImportFailedError(
                f"tabela {table.name} w bazie nie zgadza się z plikiem {table.name}.csv, "
                f"różnice w kolumnach: {', '.join(different)}"
            )
    return True


def insert_rows(connection: psycopg.Connection, table: Table) -> None:
    columns = sql.SQL(", ").join(sql.Identifier(column.name) for column in table.columns)
    statement = sql.SQL("COPY {} ({}) FROM STDIN").format(sql.Identifier(table.name), columns)
    try:
        with connection.cursor() as cursor, cursor.copy(statement) as copy:
            for row in table.rows:
                copy.write_row(row)
    except (psycopg.DataError, psycopg.IntegrityError) as error:
        raise ImportFailedError(f"nie udało się wczytać {table.name}.csv: {error}") from error


def advance_identity(connection: psycopg.Connection, table: Table) -> None:
    """Import podaje własne numery, a to nie przesuwa licznika. Bez tego nowy wiersz dostałby zajęty numer."""
    key = table.primary_key
    if key.sql_type is not SqlType.BIGINT:
        return
    next_value = max(1, max(row[0] for row in table.rows) + 1)
    connection.execute(
        "SELECT setval(pg_get_serial_sequence(%s, %s), %s, false)", [table.name, key.name, next_value]
    )


def import_tables(connection: psycopg.Connection, tables: list[Table]) -> bool:
    """Tworzy i wypełnia wszystkie tabele w jednej transakcji. Zwraca False, gdy były już w bazie.

    Istniejących tabel nie uzupełnia: symulacja mogła celowo usunąć lub zmienić ich wiersze.
    """
    with connection.transaction():
        if is_already_imported(connection, tables):
            return False
        for table in tables:
            connection.execute(create_table_statement(table))
            insert_rows(connection, table)
            advance_identity(connection, table)
    return True
