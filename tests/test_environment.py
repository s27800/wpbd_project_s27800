"""Sprawdza, czy zainstalowane środowisko nadaje się do pracy nad projektem."""

from __future__ import annotations


def test_libraries_import():
    import confluent_kafka.schema_registry.avro  # noqa: F401
    import delta  # noqa: F401
    import psycopg  # noqa: F401


def test_spark_runs_python_workers(spark):
    # createDataFrame z danych Pythona uruchamia proces roboczy, który zawodzi przy złej wersji Pythona.
    df = spark.createDataFrame([("filtr oleju", 2)], "name string, quantity int")
    assert [tuple(row) for row in df.collect()] == [("filtr oleju", 2)]
