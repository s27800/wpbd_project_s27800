"""Struktura tabel odczytana z plików CSV: typy kolumn, klucze i polecenia CREATE TABLE.

Nazwa pliku to nazwa tabeli, a nagłówek to kolumny. Klucze wynikają z nazw:
- pierwsza kolumna zakończona na _id to klucz główny,
- kolumna o nazwie klucza głównego innej tabeli to klucz obcy.
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

from psycopg import sql

Value = int | Decimal | datetime | str | None

IDENTIFIER = re.compile(r"[a-z][a-z0-9_]{0,62}")  # PostgreSQL skraca nazwy dłuższe niż 63 znaki
# Zero na początku oznacza kod, np. numer katalogowy, a nie liczbę.
INTEGER = re.compile(r"-?(0|[1-9][0-9]*)")
DECIMAL = re.compile(r"-?(0|[1-9][0-9]*)(\.[0-9]+)?")
TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?(?P<zone>Z|[+-]\d{2}:\d{2})?", re.ASCII)
BIGINT_LIMIT = 2**63


class CsvSchemaError(ValueError):
    """Plik CSV, z którego nie da się jednoznacznie zbudować tabeli."""


class SqlType(Enum):
    BIGINT = "BIGINT"
    NUMERIC = "NUMERIC"
    TIMESTAMPTZ = "TIMESTAMPTZ"
    TEXT = "TEXT"


@dataclass(frozen=True)
class Column:
    name: str
    sql_type: SqlType
    nullable: bool


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[Column, ...]
    rows: tuple[tuple[Value, ...], ...]
    foreign_keys: dict[str, str]  # kolumna -> tabela, na którą wskazuje

    @property
    def primary_key(self) -> Column:
        return self.columns[0]


def is_bigint(value: str) -> bool:
    return INTEGER.fullmatch(value) is not None and -BIGINT_LIMIT <= int(value) < BIGINT_LIMIT


def infer_type(values: list[str]) -> tuple[SqlType, Callable[[str], Value]]:
    """Najwęższy typ pasujący do wszystkich wartości i funkcja, która je zamienia."""
    if not values:
        return SqlType.TEXT, str
    if all(is_bigint(v) for v in values):
        return SqlType.BIGINT, int
    if all(DECIMAL.fullmatch(v) for v in values):
        return SqlType.NUMERIC, Decimal
    timestamps = [TIMESTAMP.fullmatch(v) for v in values]
    if all(timestamps):
        # Czas bez strefy każda usługa mogłaby odczytać inaczej, więc nie zgadujemy.
        if missing := [v for v, m in zip(values, timestamps, strict=True) if not m["zone"]]:
            raise CsvSchemaError(f"czas bez strefy: {missing[0]!r} (dopisz Z lub przesunięcie, np. +01:00)")
        return SqlType.TIMESTAMPTZ, datetime.fromisoformat
    return SqlType.TEXT, str


def build_column(name: str, raw_values: list[str]) -> tuple[Column, list[Value]]:
    """Pusta wartość w CSV oznacza NULL."""
    try:
        sql_type, convert = infer_type([v for v in raw_values if v])
        values = [convert(v) if v else None for v in raw_values]
    except ValueError as error:
        raise CsvSchemaError(f"kolumna {name}: {error}") from error
    return Column(name, sql_type, nullable=None in values), values


def read_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    # utf-8-sig pomija znacznik BOM, który dopisuje Excel.
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file, strict=True)
        header = next(reader, [])
        rows = []
        for row in reader:
            if len(row) != len(header):
                raise CsvSchemaError(f"wiersz {reader.line_num}: {len(row)} pól zamiast {len(header)}")
            rows.append(row)
    return header, rows


def check_header(header: list[str]) -> None:
    if not header:
        raise CsvSchemaError("plik jest pusty")
    if invalid := [name for name in header if not IDENTIFIER.fullmatch(name)]:
        raise CsvSchemaError(f"niedozwolona nazwa kolumny: {invalid[0]!r} (małe litery, cyfry i podkreślenia)")
    if repeated := [name for name, count in Counter(header).items() if count > 1]:
        raise CsvSchemaError(f"powtórzona kolumna: {repeated[0]}")
    if not header[0].endswith("_id"):
        raise CsvSchemaError(f"pierwsza kolumna ma być kluczem głównym z końcówką _id, a jest: {header[0]}")


def parse_table(path: Path) -> Table:
    if not IDENTIFIER.fullmatch(path.stem):
        raise CsvSchemaError("nazwa pliku nie nadaje się na nazwę tabeli (małe litery, cyfry i podkreślenia)")
    header, rows = read_rows(path)
    check_header(header)
    if not rows:
        raise CsvSchemaError("brak wierszy, więc nie da się rozpoznać typów")
    built = [build_column(name, list(values)) for name, values in zip(header, zip(*rows, strict=True), strict=True)]
    keys = built[0][1]
    if None in keys:
        raise CsvSchemaError(f"pusta wartość klucza głównego {header[0]}")
    if repeated := [key for key, count in Counter(keys).items() if count > 1]:
        raise CsvSchemaError(f"powtórzona wartość klucza głównego {header[0]}: {repeated[0]}")
    return Table(
        name=path.stem,
        columns=tuple(column for column, _ in built),
        rows=tuple(zip(*(values for _, values in built), strict=True)),
        foreign_keys={},
    )


def read_table(path: Path) -> Table:
    try:
        return parse_table(path)
    except (CsvSchemaError, csv.Error, UnicodeDecodeError) as error:
        raise CsvSchemaError(f"{path.name}: {error}") from error


def link_tables(tables: list[Table]) -> list[Table]:
    """Dodaje klucze obce i ustawia tabele tak, żeby wskazywana powstała przed wskazującą."""
    owners: dict[str, str] = {}
    key_types: dict[str, SqlType] = {}
    for table in tables:
        key = table.primary_key.name
        if key in owners:
            raise CsvSchemaError(f"tabele {owners[key]} i {table.name} mają ten sam klucz główny {key}")
        owners[key] = table.name
        key_types[key] = table.primary_key.sql_type

    linked = {}
    for table in tables:
        for column in table.columns[1:]:
            if (expected := key_types.get(column.name, column.sql_type)) is not column.sql_type:
                raise CsvSchemaError(
                    f"{table.name}.csv: kolumna {column.name} została rozpoznana jako {column.sql_type.value}, "
                    f"a klucz w {owners[column.name]}.csv jako {expected.value}"
                )
        foreign_keys = {c.name: owners[c.name] for c in table.columns[1:] if c.name in owners}
        linked[table.name] = Table(table.name, table.columns, table.rows, foreign_keys)
    try:
        order = list(TopologicalSorter({t.name: t.foreign_keys.values() for t in linked.values()}).static_order())
    except CycleError as error:
        raise CsvSchemaError(f"tabele wskazują na siebie nawzajem: {', '.join(error.args[1])}") from error
    return [linked[name] for name in order]


def read_tables(directory: Path) -> list[Table]:
    """Wszystkie pliki CSV z katalogu jako tabele, w kolejności tworzenia."""
    paths = sorted(directory.glob("*.csv"))
    if not paths:
        raise CsvSchemaError(f"brak plików CSV w katalogu {directory}")
    return link_tables([read_table(path) for path in paths])


def column_definition(table: Table, column: Column) -> sql.Composed:
    parts = [sql.Identifier(column.name), sql.SQL(column.sql_type.value)]
    if column is table.primary_key:
        if column.sql_type is SqlType.BIGINT:
            # Baza sama nada numery wierszom, które dojdą po imporcie.
            parts.append(sql.SQL("GENERATED BY DEFAULT AS IDENTITY"))
        parts.append(sql.SQL("PRIMARY KEY"))
    elif not column.nullable:
        parts.append(sql.SQL("NOT NULL"))
    if target := table.foreign_keys.get(column.name):
        parts.append(sql.SQL("REFERENCES {} ({})").format(sql.Identifier(target), sql.Identifier(column.name)))
    return sql.SQL(" ").join(parts)


def create_table_statement(table: Table) -> sql.Composed:
    definitions = [column_definition(table, column) for column in table.columns]
    return sql.SQL("CREATE TABLE {} ({})").format(sql.Identifier(table.name), sql.SQL(", ").join(definitions))
