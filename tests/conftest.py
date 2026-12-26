"""Wspólna konfiguracja testów."""

from __future__ import annotations

import os
import sys

import pytest

# Bez tego Spark szuka polecenia python3, które na Windowsie bywa atrapą ze sklepu Microsoft.
os.environ["PYSPARK_PYTHON"] = os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable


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
