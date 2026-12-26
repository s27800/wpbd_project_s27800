"""Rozpoznawanie typów i kluczy z CSV. Te typy przejdą dalej do schematów AVRO i Sparka."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from simulator.csv_schema import CsvSchemaError, SqlType, create_table_statement, infer_type, read_table, read_tables

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
BIGINT, NUMERIC, TIMESTAMPTZ, TEXT = SqlType


def write(directory: Path, **files: str) -> Path:
    for name, content in files.items():
        (directory / f"{name}.csv").write_text(content, encoding="utf-8", newline="")
    return directory


@pytest.mark.parametrize(("values", "expected"), [
    (["1", "25", "0", "-7"], BIGINT),
    (["9223372036854775807", "-9223372036854775808"], BIGINT),
    (["9223372036854775808"], NUMERIC),  # o jeden za dużo dla BIGINT
    (["10.50", "3.00"], NUMERIC),
    (["10", "10.50"], NUMERIC),
    (["0.99"], NUMERIC),
    # Kody z zerem na początku straciłyby je jako liczby.
    (["0986", "1234"], TEXT),
    (["00.50"], TEXT),
    (["10,50"], TEXT),
    (["1e5"], TEXT),
    (["+48"], TEXT),
    ([" 5"], TEXT),
    (["٣"], TEXT),  # cyfra arabska, którą \d i int() uznają za liczbę
    (["308", "Golf"], TEXT),
    (["2026-10-01T13:12:53Z", "2026-10-01T13:12:53.123+02:00", "2026-10-01 13:12+01:00"], TIMESTAMPTZ),
    (["2026-10-01T13:12:53Z", "wkrótce"], TEXT),
    (["2026-10-01"], TEXT),
    ([], TEXT),
])
def test_infer_type(values, expected):
    assert infer_type(values)[0] is expected


def test_values_are_converted_without_losing_precision(tmp_path):
    write(tmp_path, items="item_id,code,price,created\n1,0986,0.10,2026-10-01T13:12:53Z\n")
    row = read_table(tmp_path / "items.csv").rows[0]
    assert row == (1, "0986", Decimal("0.10"), datetime(2026, 10, 1, 13, 12, 53, tzinfo=UTC))
    assert isinstance(row[2], Decimal)
    assert row[3].utcoffset() == timedelta(0)


def test_empty_value_becomes_null(tmp_path):
    write(tmp_path, items="item_id,size,note\n1,,\n2,5,\n")
    table = read_table(tmp_path / "items.csv")
    assert [(c.sql_type, c.nullable) for c in table.columns] == [(BIGINT, False), (BIGINT, True), (TEXT, True)]
    assert table.rows == ((1, None, None), (2, 5, None))


def test_excel_byte_order_mark_is_ignored(tmp_path):
    (tmp_path / "items.csv").write_text("item_id\n1\n", encoding="utf-8-sig")
    assert read_table(tmp_path / "items.csv").primary_key.name == "item_id"


@pytest.mark.parametrize(("content", "message"), [
    ("", "plik jest pusty"),
    ("item_id,name\n", "brak wierszy"),
    ("item_id,name,name\n1,a,b\n", "powtórzona kolumna: name"),
    ("item_id,Nazwa części\n1,a\n", "niedozwolona nazwa kolumny"),
    (f"item_id,{'x' * 64}\n1,a\n", "niedozwolona nazwa kolumny"),
    ("name,item_id\na,1\n", "pierwsza kolumna ma być kluczem głównym"),
    ("item_id,name\n1,a\n1,b\n", "powtórzona wartość klucza głównego item_id: 1"),
    ("item_id,name\n1,a\n,b\n", "pusta wartość klucza głównego"),
    ("item_id,name\n1,a\n2\n", "wiersz 3: 1 pól zamiast 2"),
    ("item_id,name\n1,a,b\n", "wiersz 2: 3 pól zamiast 2"),
    ('item_id,name\n1,"a\n', "unexpected end of data"),
    ("item_id,created\n1,2026-10-01T10:00:00\n", "kolumna created: czas bez strefy"),
    ("item_id,created\n1,2026-13-01T10:00:00Z\n", "kolumna created: "),
])
def test_invalid_file_is_reported_with_its_name(tmp_path, content, message):
    write(tmp_path, items=content)
    with pytest.raises(CsvSchemaError) as error:
        read_table(tmp_path / "items.csv")
    assert str(error.value).startswith("items.csv: ")
    assert message in str(error.value)


def test_wrong_encoding_is_reported(tmp_path):
    (tmp_path / "items.csv").write_bytes("item_id,name\n1,Łódź\n".encode("cp1250"))
    with pytest.raises(CsvSchemaError, match=r"^items\.csv: "):
        read_table(tmp_path / "items.csv")


def test_invalid_file_name(tmp_path):
    (tmp_path / "Moje Dane.csv").write_text("item_id\n1\n", encoding="utf-8")
    with pytest.raises(CsvSchemaError, match="nazwa pliku"):
        read_tables(tmp_path)


def test_missing_files(tmp_path):
    with pytest.raises(CsvSchemaError, match="brak plików CSV"):
        read_tables(tmp_path)


def test_referenced_table_is_created_first(tmp_path):
    # Alfabetycznie a_lines byłoby pierwsze, ale wskazuje na z_items.
    write(tmp_path, a_lines="line_id,item_id\n1,1\n", z_items="item_id\n1\n")
    tables = read_tables(tmp_path)
    assert [t.name for t in tables] == ["z_items", "a_lines"]
    assert tables[1].foreign_keys == {"item_id": "z_items"}


@pytest.mark.parametrize(("files", "message"), [
    ({"a": "a_id,b_id\n1,1\n", "b": "b_id,a_id\n1,1\n"}, "nawzajem"),
    ({"a": "x_id\n1\n", "b": "x_id\n1\n"}, "ten sam klucz główny x_id"),
])
def test_ambiguous_relations(tmp_path, files, message):
    write(tmp_path, **files)
    with pytest.raises(CsvSchemaError, match=message):
        read_tables(tmp_path)


def test_foreign_key_type_must_match_primary_key(tmp_path):
    # Jedno 013 zamiast 13 zmienia całą kolumnę w tekst.
    write(tmp_path, a="a_id,b_id\n1,013\n", b="b_id\n13\n")
    with pytest.raises(CsvSchemaError, match=r"^a\.csv: kolumna b_id .* TEXT, a klucz w b\.csv jako BIGINT"):
        read_tables(tmp_path)


def test_text_primary_key_has_no_identity(tmp_path):
    write(tmp_path, items="item_id,size\nA1,5\nA2,\n")
    statement = create_table_statement(read_table(tmp_path / "items.csv")).as_string()
    assert statement == 'CREATE TABLE "items" ("item_id" TEXT PRIMARY KEY, "size" BIGINT)'


def test_project_data():
    tables = {t.name: t for t in read_tables(DATA_DIR)}
    assert list(tables) == ["customers", "parts", "orders"]
    assert [len(t.rows) for t in tables.values()] == [50, 100, 200]
    types = {name: [c.sql_type for c in t.columns] for name, t in tables.items()}
    assert types == {
        "customers": [BIGINT, TEXT, TEXT, TEXT, TEXT],
        "parts": [BIGINT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, NUMERIC, BIGINT],
        "orders": [BIGINT, BIGINT, BIGINT, BIGINT, NUMERIC, TEXT, TIMESTAMPTZ],
    }
    assert not any(c.nullable for t in tables.values() for c in t.columns)
    assert create_table_statement(tables["orders"]).as_string() == (
        'CREATE TABLE "orders" ('
        '"order_id" BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, '
        '"customer_id" BIGINT NOT NULL REFERENCES "customers" ("customer_id"), '
        '"part_id" BIGINT NOT NULL REFERENCES "parts" ("part_id"), '
        '"quantity" BIGINT NOT NULL, '
        '"unit_price" NUMERIC NOT NULL, '
        '"status" TEXT NOT NULL, '
        '"order_timestamp" TIMESTAMPTZ NOT NULL)'
    )
