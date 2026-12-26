# Mini Data Platform

Projekt z przedmiotu WPBD (s27800). Platforma danych w kontenerach Docker dla fikcyjnej hurtowni części samochodowych: symuluje sprzedaż, przechwytuje zmiany w bazie i zapisuje przetworzone dane w jeziorze danych.

```text
symulator (Python) -> PostgreSQL -> Debezium -> Kafka + Schema Registry (AVRO) -> Spark -> MinIO (Delta)
```

**Stan:** działa baza PostgreSQL i symulator, który na bieżąco tworzy i zmienia zamówienia. Pozostałe usługi powstają w kolejnych zadaniach.

## Wymagania

- Docker Desktop z Docker Compose v2
- [uv](https://docs.astral.sh/uv/), które samo pobiera Pythona 3.11
- Java 17 lub 21, tylko do lokalnych testów Sparka

## Środowisko

```bash
uv sync
cp .env.example .env
py -3 scripts/testy.py
```

Poza Windowsem zamiast `py -3` użyj `uv run python`.

## Uruchomienie

```bash
docker compose up -d --build --wait      # budowa obrazów, start i oczekiwanie na gotowość
docker compose logs -f simulator         # zdarzenia na żywo, Ctrl+C kończy podgląd
py -3 scripts/testy.py --integracja      # testy na działających usługach
docker compose down                      # zatrzymanie, dane zostają na wolumenie
```

| Usługa | Adres na tym komputerze | Dane logowania |
|---|---|---|
| PostgreSQL | `127.0.0.1:5434` (`POSTGRES_PORT`) | z pliku `.env` |

Nazwa użytkownika, hasło i nazwa bazy są zapisywane przy pierwszym starcie. Późniejsza zmiana w `.env` nie zmieni ich w istniejącej bazie.

### Symulator

Przy pierwszym starcie tworzy tabele na podstawie plików z `data/` i wczytuje dane. Potem co 2 sekundy wykonuje jedno zdarzenie: nowe zamówienie, zmianę statusu, anulowanie, zmianę ceny, dostawę albo usunięcie anulowanego zamówienia. Tempo zmienia `SIMULATION_INTERVAL_SECONDS` w `.env`; po zmianie uruchom ponownie `docker compose up -d`.

Po restarcie kontynuuje od bieżącego stanu bazy, więc późniejsze zmiany w plikach CSV nie trafią do istniejących tabel. Gdy baza przestaje odpowiadać, ponawia połączenie, a gdy operacja utknie na minutę, kończy pracę i Docker uruchamia go od nowa. Stan `unhealthy` w `docker compose ps` oznacza, że od dłuższego czasu nie udało się żadne zdarzenie.

## Foldery

| Folder | Zawartość |
|---|---|
| `data/` | dane startowe CSV |
| `simulator/` | import danych i symulacja sprzedaży |
| `connect/` | Debezium i konfiguracja konektora |
| `consumer/` | konsument sprawdzający wiadomości w Kafce |
| `spark/` | przetwarzanie strumieniowe i zapis do MinIO |
| `tests/` | testy, osobny folder na zadanie |
| `docs/` | [wymagania](docs/WYMAGANIA.md) i plany |
