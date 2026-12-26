"""Ustawienia symulatora: brakująca lub błędna zmienna ma dać zrozumiały komunikat."""

from __future__ import annotations

import pytest
from psycopg.conninfo import conninfo_to_dict

from simulator.config import ConfigError, load_config

ENV = {
    "POSTGRES_HOST": "postgres",
    "POSTGRES_PORT": "5432",
    "POSTGRES_USER": "app",
    "POSTGRES_PASSWORD": "tajne hasło 'x'",
    "POSTGRES_DB": "autoparts",
    "SIMULATION_INTERVAL_SECONDS": "0.5",
}


def test_valid_config():
    config = load_config(ENV)
    dsn = conninfo_to_dict(config.dsn)
    assert (dsn["host"], dsn["port"], dsn["password"]) == ("postgres", "5432", ENV["POSTGRES_PASSWORD"])
    assert config.interval_seconds == 0.5


def test_waiting_for_database_is_limited():
    dsn = conninfo_to_dict(load_config(ENV).dsn)
    assert "lock_timeout=5s" in dsn["options"]
    assert "statement_timeout=30s" in dsn["options"]
    assert dsn["connect_timeout"] == "5"


def test_password_is_not_printed():
    assert "tajne" not in repr(load_config(ENV))


@pytest.mark.parametrize("name", ENV)
@pytest.mark.parametrize("value", [None, ""])
def test_missing_variable_is_named(name, value):
    env = {**ENV, name: value} if value is not None else {k: v for k, v in ENV.items() if k != name}
    with pytest.raises(ConfigError, match=name):
        load_config(env)


@pytest.mark.parametrize("value", ["0", "-1", "abc", "nan", "inf", "2s"])
def test_invalid_interval(value):
    with pytest.raises(ConfigError, match="SIMULATION_INTERVAL_SECONDS"):
        load_config({**ENV, "SIMULATION_INTERVAL_SECONDS": value})
