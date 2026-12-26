"""Spójność danych startowych. Błąd w CSV przeszedłby przez bazę i Kafkę aż do MinIO."""

from __future__ import annotations

import csv
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
COLUMNS = {
    "customers": ["customer_id", "name", "customer_type", "email", "city"],
    "parts": ["part_id", "part_number", "name", "category", "manufacturer", "car_brand", "car_model", "price",
              "stock_quantity"],
    "orders": ["order_id", "customer_id", "part_id", "quantity", "unit_price", "status", "order_timestamp"],
}
ROW_COUNTS = {"customers": 50, "parts": 100, "orders": 200}
KEYS = {"customers": "customer_id", "parts": "part_id", "orders": "order_id"}
MONEY = re.compile(r"\d+\.\d{2}")


@pytest.fixture(scope="module")
def tables() -> dict[str, list[dict[str, str]]]:
    result = {}
    for name in COLUMNS:
        with open(DATA_DIR / f"{name}.csv", encoding="utf-8", newline="") as file:
            result[name] = list(csv.DictReader(file, strict=True))
    return result


def test_only_expected_files():
    assert {path.stem for path in DATA_DIR.glob("*.csv")} == set(COLUMNS)


@pytest.mark.parametrize("name", COLUMNS)
def test_table_shape(tables, name):
    rows = tables[name]
    assert list(rows[0]) == COLUMNS[name]
    assert len(rows) == ROW_COUNTS[name]
    # DictReader oznacza brakującą wartość jako None, a nadmiarową zapisuje pod kluczem None.
    assert all(None not in row and all(row.values()) for row in rows)


@pytest.mark.parametrize("name", COLUMNS)
def test_no_surrounding_whitespace(tables, name):
    assert all(value == value.strip() for row in tables[name] for value in row.values())


@pytest.mark.parametrize(("name", "column"), [*KEYS.items(), ("customers", "email"), ("parts", "part_number")])
def test_unique_values(tables, name, column):
    values = [row[column] for row in tables[name]]
    assert len(values) == len(set(values))


@pytest.mark.parametrize("target", ["customers", "parts"])
def test_orders_reference_existing_rows(tables, target):
    key = KEYS[target]
    assert {row[key] for row in tables["orders"]} <= {row[key] for row in tables[target]}


def test_customers(tables):
    rows = tables["customers"]
    assert {row["customer_type"] for row in rows} == {"workshop", "individual"}
    assert all(re.fullmatch(r"[a-z0-9.]+@example\.com", row["email"]) for row in rows)


def test_parts(tables):
    rows = tables["parts"]
    assert all(MONEY.fullmatch(row["price"]) and Decimal(row["price"]) > 0 for row in rows)
    assert all(int(row["stock_quantity"]) >= 0 for row in rows)
    # Numery z zerami na początku sprawdzają, czy import nie zamieni ich na liczby.
    assert any(re.fullmatch(r"0\d+", row["part_number"]) for row in rows)


def test_orders(tables):
    rows = tables["orders"]
    assert {row["status"] for row in rows} == {"new", "paid", "shipped", "delivered", "cancelled"}
    assert all(int(row["quantity"]) > 0 for row in rows)
    assert all(MONEY.fullmatch(row["unit_price"]) and Decimal(row["unit_price"]) > 0 for row in rows)


def test_order_timestamps_are_utc_and_ascending(tables):
    # strptime z literalnym Z odrzuca czas bez strefy i z inną strefą.
    timestamps = [datetime.strptime(row["order_timestamp"], "%Y-%m-%dT%H:%M:%SZ") for row in tables["orders"]]
    assert timestamps == sorted(timestamps)


def test_polish_characters_survive(tables):
    text = "".join(row["name"] for name in ("customers", "parts") for row in tables[name])
    assert set("ąęłńóśźż") <= set(text.lower())
    assert "\ufffd" not in text
