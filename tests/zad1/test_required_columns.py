"""Pliki CSV poprawne same w sobie, ale nienadające się do symulacji, mają być odrzucone przed importem."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from simulator.csv_schema import CsvSchemaError, read_tables
from simulator.simulation import check_tables

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def tables_with(directory: Path, name: str, change):
    """Dane projektu, w których wiersze jednego pliku przeszły przez funkcję change."""
    for source in DATA_DIR.glob("*.csv"):
        with open(source, encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file))
        if source.stem == name:
            rows = [change(index, row) for index, row in enumerate(rows)]
        with open(directory / source.name, "w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, rows[0])
            writer.writeheader()
            writer.writerows(rows)
    return read_tables(directory)


def test_project_data_is_accepted():
    check_tables(read_tables(DATA_DIR))


@pytest.mark.parametrize(("name", "change", "message"), [
    ("parts", lambda i, row: {**row, "stock_quantity": "26 szt" if i == 0 else row["stock_quantity"]},
     "parts.csv: kolumna stock_quantity została rozpoznana jako TEXT, a symulacja wymaga BIGINT"),
    ("parts", lambda i, row: {**row, "price": row["price"].split(".")[0]},
     "parts.csv: kolumna price została rozpoznana jako BIGINT, a symulacja wymaga NUMERIC"),
    ("orders", lambda i, row: {**row, "unit_price": row["unit_price"].split(".")[0]},
     "orders.csv: kolumna unit_price została rozpoznana jako BIGINT, a symulacja wymaga NUMERIC"),
    ("orders", lambda i, row: {**row, "quantity": "" if i == 5 else row["quantity"]},
     "orders.csv: kolumna quantity ma puste wartości"),
    ("parts", lambda i, row: {k: v for k, v in row.items() if k != "price"}, "parts.csv: brak kolumny price"),
])
def test_unusable_column_is_reported(tmp_path, name, change, message):
    with pytest.raises(CsvSchemaError) as error:
        check_tables(tables_with(tmp_path, name, change))
    assert str(error.value).startswith(message)


def test_missing_file_is_reported():
    with pytest.raises(CsvSchemaError, match=r"brak pliku orders\.csv"):
        check_tables([table for table in read_tables(DATA_DIR) if table.name != "orders"])
