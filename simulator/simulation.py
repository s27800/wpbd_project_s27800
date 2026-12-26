"""Zdarzenia sprzedażowe hurtowni. Każde to osobna transakcja, więc Debezium zobaczy je w całości albo wcale."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from random import Random
from typing import LiteralString

import psycopg

from simulator.csv_schema import CsvSchemaError, SqlType, Table

NEXT_STATUS = {"new": "paid", "paid": "shipped", "shipped": "delivered"}
CANCELLABLE = ["new", "paid"]  # wysłanego towaru nie da się już zatrzymać

MAX_QUANTITY = 4
MAX_WORKSHOP_QUANTITY = 10
LOW_STOCK = 10
DELIVERY_QUANTITY = (30, 60)
MAX_PRICE_CHANGE_PERMILLE = 50
CENT = Decimal("0.01")


# Rozpoznany typ zależy od wartości w pliku, np. same pełne kwoty dałyby BIGINT i utratę groszy.
REQUIRED_COLUMNS = {
    "customers": {"customer_id": SqlType.BIGINT, "customer_type": SqlType.TEXT},
    "parts": {"part_id": SqlType.BIGINT, "price": SqlType.NUMERIC, "stock_quantity": SqlType.BIGINT},
    "orders": {
        "order_id": SqlType.BIGINT,
        "customer_id": SqlType.BIGINT,
        "part_id": SqlType.BIGINT,
        "quantity": SqlType.BIGINT,
        "unit_price": SqlType.NUMERIC,
        "status": SqlType.TEXT,
        "order_timestamp": SqlType.TIMESTAMPTZ,
    },
}


class SimulationError(RuntimeError):
    """Stan bazy, w którym nie da się wykonać żadnego zdarzenia."""


def check_tables(tables: list[Table]) -> None:
    """Sprawdza przed importem, czy na tych tabelach da się prowadzić symulację."""
    columns = {table.name: {column.name: column for column in table.columns} for table in tables}
    for table, required in REQUIRED_COLUMNS.items():
        if table not in columns:
            raise CsvSchemaError(f"brak pliku {table}.csv")
        for name, sql_type in required.items():
            column = columns[table].get(name)
            if column is None:
                raise CsvSchemaError(f"{table}.csv: brak kolumny {name}")
            if column.sql_type is not sql_type:
                raise CsvSchemaError(
                    f"{table}.csv: kolumna {name} została rozpoznana jako {column.sql_type.value}, "
                    f"a symulacja wymaga {sql_type.value}. Sprawdź, czy wszystkie wartości mają właściwy format"
                )
            if column.nullable:
                raise CsvSchemaError(f"{table}.csv: kolumna {name} ma puste wartości")


def pick_row(connection: psycopg.Connection, rng: Random, query: LiteralString, params: tuple = ()) -> tuple | None:
    """Losuje i blokuje jeden wiersz zapytania, którego pierwsza kolumna jest kluczem.

    Losuje generator Pythona, a nie ORDER BY random(), żeby przebieg dało się powtórzyć.
    """
    count = connection.execute(f"SELECT count(*) FROM ({query}) AS candidates", params).fetchone()[0]
    if count == 0:
        return None
    row = connection.execute(f"{query} ORDER BY 1 LIMIT 1 OFFSET %s", [*params, rng.randrange(count)]).fetchone()
    if row is None:
        return None
    # Osobne zapytanie, bo OFFSET z FOR UPDATE zablokowałby też wszystkie pominięte wiersze.
    return connection.execute(
        f"SELECT * FROM ({query}) AS candidates (key) WHERE key = %s FOR UPDATE", [*params, row[0]]
    ).fetchone()


# Funkcje zdarzeń zwracają opis albo None, gdy zdarzenie jest niemożliwe. W tym drugim przypadku nic nie zapisują.


def create_order(connection: psycopg.Connection, rng: Random) -> str | None:
    customer = pick_row(connection, rng, "SELECT customer_id, customer_type FROM customers")
    part = pick_row(connection, rng, "SELECT part_id, price, stock_quantity FROM parts WHERE stock_quantity > 0")
    if customer is None or part is None:
        return None
    customer_id, customer_type = customer
    part_id, price, stock = part
    limit = MAX_WORKSHOP_QUANTITY if customer_type == "workshop" else MAX_QUANTITY
    quantity = min(stock, rng.randint(1, limit))
    order_id = connection.execute(
        """
        INSERT INTO orders (customer_id, part_id, quantity, unit_price, status, order_timestamp)
        VALUES (%s, %s, %s, %s, 'new', now())
        RETURNING order_id
        """,
        [customer_id, part_id, quantity, price],
    ).fetchone()[0]
    change_stock(connection, part_id, -quantity)
    return f"nowe zamówienie {order_id}: część {part_id}, {quantity} szt. po {price}"


def advance_order(connection: psycopg.Connection, rng: Random) -> str | None:
    order = pick_row(
        connection, rng, "SELECT order_id, status FROM orders WHERE status = ANY(%s)", (list(NEXT_STATUS),)
    )
    if order is None:
        return None
    order_id, status = order
    set_status(connection, order_id, NEXT_STATUS[status])
    return f"zmiana statusu zamówienia {order_id}: {status} -> {NEXT_STATUS[status]}"


def cancel_order(connection: psycopg.Connection, rng: Random) -> str | None:
    order = pick_row(
        connection, rng, "SELECT order_id, part_id, quantity FROM orders WHERE status = ANY(%s)", (CANCELLABLE,)
    )
    if order is None:
        return None
    order_id, part_id, quantity = order
    set_status(connection, order_id, "cancelled")
    change_stock(connection, part_id, quantity)
    return f"anulowanie zamówienia {order_id}: {quantity} szt. części {part_id} wraca do magazynu"


def change_price(connection: psycopg.Connection, rng: Random) -> str | None:
    part = pick_row(connection, rng, "SELECT part_id, price FROM parts")
    if part is None:
        return None
    part_id, price = part
    permille = rng.choice([-1, 1]) * rng.randint(1, MAX_PRICE_CHANGE_PERMILLE)
    new_price = max(CENT, (price * (1000 + permille) / 1000).quantize(CENT))
    if new_price == price:  # przy cenie kilku groszy zmiana ginie w zaokrągleniu
        return None
    connection.execute("UPDATE parts SET price = %s WHERE part_id = %s", [new_price, part_id])
    return f"zmiana ceny części {part_id}: {price} -> {new_price}"


def receive_delivery(connection: psycopg.Connection, rng: Random) -> str | None:
    part = pick_row(connection, rng, "SELECT part_id FROM parts WHERE stock_quantity < %s", (LOW_STOCK,))
    if part is None:
        return None
    quantity = rng.randint(*DELIVERY_QUANTITY)
    change_stock(connection, part[0], quantity)
    return f"dostawa części {part[0]}: {quantity} szt."


def delete_order(connection: psycopg.Connection, rng: Random) -> str | None:
    """Usuwa tylko anulowane zamówienia, których towar wrócił już do magazynu."""
    order = pick_row(connection, rng, "SELECT order_id FROM orders WHERE status = 'cancelled'")
    if order is None:
        return None
    connection.execute("DELETE FROM orders WHERE order_id = %s", order)
    return f"usunięcie zamówienia {order[0]}"


def set_status(connection: psycopg.Connection, order_id: int, status: str) -> None:
    connection.execute("UPDATE orders SET status = %s WHERE order_id = %s", [status, order_id])


def change_stock(connection: psycopg.Connection, part_id: int, difference: int) -> None:
    connection.execute(
        "UPDATE parts SET stock_quantity = stock_quantity + %s WHERE part_id = %s", [difference, part_id]
    )


# Zamówienie wymaga trzech zmian statusu, więc musi być ich ponad dwa razy więcej niż nowych zamówień.
# Inaczej niezrealizowanych zamówień stale by przybywało.
EVENT_WEIGHTS: dict[Callable[[psycopg.Connection, Random], str | None], int] = {
    create_order: 22,
    advance_order: 60,
    cancel_order: 5,
    change_price: 5,
    receive_delivery: 5,
    delete_order: 3,
}


def run_event(connection: psycopg.Connection, rng: Random) -> str:
    """Wykonuje jedno losowe zdarzenie i zwraca jego opis. Niemożliwe zastępuje innym."""
    candidates = dict(EVENT_WEIGHTS)
    with connection.transaction():
        while candidates:
            event = rng.choices(list(candidates), weights=list(candidates.values()))[0]
            if description := event(connection, rng):
                return description
            del candidates[event]
    raise SimulationError("żadne zdarzenie nie jest możliwe: w bazie brakuje klientów, części lub zamówień")
