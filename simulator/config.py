"""Ustawienia symulatora ze zmiennych środowiskowych."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from psycopg.conninfo import make_conninfo


# Bez limitów cudza blokada wiersza lub zerwana sieć zatrzymałaby symulator bez żadnego błędu.
TIMEOUTS = {
    "connect_timeout": 5,
    "options": "-c lock_timeout=5s -c statement_timeout=30s",
    "keepalives_idle": 10,
    "keepalives_interval": 5,
    "keepalives_count": 3,
    "tcp_user_timeout": 25_000,  # milisekundy
}


class ConfigError(ValueError):
    """Brakująca lub błędna zmienna środowiskowa."""


@dataclass(frozen=True)
class Config:
    dsn: str = field(repr=False)  # zawiera hasło
    interval_seconds: float
    health_file: Path = Path("/tmp/healthy_until")


def required(env: Mapping[str, str], name: str) -> str:
    if not (value := env.get(name)):
        raise ConfigError(f"brak zmiennej środowiskowej {name}")
    return value


def load_config(env: Mapping[str, str]) -> Config:
    raw_interval = required(env, "SIMULATION_INTERVAL_SECONDS")
    try:
        interval = float(raw_interval)
    except ValueError:
        interval = math.nan
    if not 0 < interval < math.inf:
        raise ConfigError(f"SIMULATION_INTERVAL_SECONDS ma być liczbą większą od zera, a jest: {raw_interval!r}")
    return Config(
        dsn=make_conninfo(
            host=required(env, "POSTGRES_HOST"),
            port=required(env, "POSTGRES_PORT"),
            user=required(env, "POSTGRES_USER"),
            password=required(env, "POSTGRES_PASSWORD"),
            dbname=required(env, "POSTGRES_DB"),
            application_name="simulator",
            **TIMEOUTS,
        ),
        interval_seconds=interval,
    )
