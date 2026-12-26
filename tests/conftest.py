"""Wspólna konfiguracja testów."""

from __future__ import annotations

import os
import sys

import pytest

# Bez tego Spark szuka polecenia python3, które na Windowsie bywa atrapą ze sklepu Microsoft.
os.environ["PYSPARK_PYTHON"] = os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable


@pytest.fixture(scope="session")
def postgres_dsn() -> str:
    """Połączenie z bazą z hosta. Zmienne z .env przekazuje scripts/testy.py --integracja."""
    from psycopg.conninfo import make_conninfo

    return make_conninfo(
        host="127.0.0.1",
        port=os.environ["POSTGRES_PORT"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        dbname=os.environ["POSTGRES_DB"],
    )


@pytest.fixture(scope="session")
def spark():
    """Lokalny Spark do testowania transformacji. Bez Kafki, MinIO i zapisu plików."""
    from pyspark.sql import SparkSession

    session = (
        SparkSession.builder.master("local[1]")
        .appName("tests")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "1")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    yield session
    session.stop()
