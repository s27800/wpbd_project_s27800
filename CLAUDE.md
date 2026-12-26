# Mini Data Platform (projekt WPBD, s27800)

Mała platforma danych w Dockerze dla fikcyjnej hurtowni części samochodowych. Kod piszą agenci, a użytkownik zatwierdza plany i przegląda wyniki. Projekt jest indywidualny.

**Język:** kod po angielsku (nazwy zmiennych, funkcji, klas, plików z kodem, tabel, kolumn, tematów i usług). Wszystko, co jest dokumentacją, po polsku: komentarze, docstringi, komunikaty programów, dokumenty, commity i PR-y. Rozmawiamy po polsku.

```text
symulator (Python) -> PostgreSQL -> Debezium -> Kafka + Schema Registry (AVRO) -> Spark -> MinIO (Delta)
```

Wymagania, decyzje i pułapki: `docs/WYMAGANIA.md`. Konfiguracja usług: `docs/NOTATKI_TECHNICZNE.md`. Przeczytaj oba przed pracą nad zadaniem.

## Struktura

| Ścieżka | Zawartość | Zadanie |
|---|---|---|
| `data/` | `customers.csv`, `parts.csv`, `orders.csv` | 1 |
| `simulator/` | import CSV i symulacja sprzedaży | 1 |
| `connect/` | obraz Kafka Connect z Debezium, konfiguracja konektora | 2 |
| `consumer/` | konsument Kafki dekodujący AVRO | 3 |
| `spark/` | obraz Sparka, joby Structured Streaming | 4, 5 |
| `docker-compose.yml` | wszystkie usługi, rozbudowywany w każdym zadaniu | 1-6 |
| `tests/zadN/` | testy zadania N; wymagające kontenerów mają `@pytest.mark.integration` | 1-6 |
| `docs/PLAN.md` | lista zadań i kroków po kolei; krok odhacz po akceptacji użytkownika | 1-6 |
| `docs/plany/zadN.md` | szczegółowe plany zadań | 1-6 |
| `scripts/testy.py`, `.claude/`, `.github/` | nasze narzędzia; zmieniaj, gdy użytkownik o to prosi | |

Zadania zależą od siebie po kolei. `docker-compose.yml` powstaje w zadaniu 1.

## Wersje

| Element | Wersja | Uwagi |
|---|---|---|
| Python lokalnie i w obrazach symulatora oraz konsumenta | 3.11 | Na Windowsie Spark 3.5 z Pythonem 3.12 się wywraca |
| Spark | 3.5.7, `spark:3.5.7-scala2.12-java17-python3-ubuntu` | W obrazie jest Python 3.10 |
| Jary Sparka | `spark-sql-kafka-0-10_2.12` i `spark-avro_2.12` 3.5.7, `delta-spark_2.12` 3.3.2, `hadoop-aws` 3.3.4, `aws-java-sdk-bundle` 1.12.262 | Wersje muszą do siebie pasować |
| Kafka, Schema Registry, konwertery AVRO | Confluent 7.7.0 | |
| Debezium | `quay.io/debezium/connect:2.7.3.Final` | Nie zawiera konwerterów AVRO Confluent |
| PostgreSQL | `postgres:15-alpine` | |
| MinIO | `RELEASE.2025-10-15T17-29-55Z`, budowane z oficjalnych źródeł (do potwierdzenia w zadaniu 5) | Używamy MinIO, bez zamiany na inny magazyn S3. Oficjalny obraz zniknął z Docker Hub |

Obrazy i jary istnieją w repozytoriach, ale nie były jeszcze uruchamiane razem. Nie używaj tagu `latest`. Zmiana wersji Sparka lub Delty wymaga zmiany w `pyproject.toml`, w Dockerfile i w tej tabeli.

## Polecenia

Uruchamiaj z katalogu głównego repo.

```bash
uv sync                                 # środowisko lokalne
py -3 scripts/testy.py --stan           # spełnione wymagania i statusy planów
py -3 scripts/testy.py --zad 1          # testy jednostkowe zadania
py -3 scripts/testy.py                  # wszystkie testy jednostkowe, równolegle
py -3 scripts/testy.py --integracja     # testy na działających kontenerach
py -3 scripts/testy.py --lint           # Ruff i poprawność docker-compose.yml
uv run pytest .claude/hooks             # testy hooków, po każdej zmianie w .claude/hooks
docker compose up -d --build            # cała platforma
```

Docker Desktop musi działać. Jeśli jest wyłączony, poproś użytkownika o uruchomienie.

## Przebieg pracy

1. `/plan-zadania N`: plan z podziałem na kroki i planem użycia agentów. **Czekaj na zatwierdzenie.**
2. `/krok N K`: jeden krok według planu, z testami i wyjaśnieniem pojęć.
3. `/commit-kroku`: commit po przeglądzie użytkownika.
4. `/uruchom-platforme`: sprawdzenie przepływu danych na żywych kontenerach.
5. `/pr-zadania N`: jeden PR na zadanie.

`/sprawdz` weryfikuje stan w dowolnym momencie. Punkt w `docs/WYMAGANIA.md` oznaczaj jako `[x]` dopiero po sprawdzeniu, że działa.

## Raport po wykonaniu planu

Po wykonaniu planu lub jego części zakończ odpowiedzią dla użytkownika, który nie śledził pracy na bieżąco. Zacznij od jednego zdania: czy cel został osiągnięty. Dalej, w tej kolejności:

1. **Co zostało zrobione:** efekty z linkami do plików, a nie lista czynności. Osobno odstępstwa od planu i rzeczy pominięte, z powodem.
2. **Podjęte decyzje:** tylko te, których plan nie rozstrzygał: co wybrano, dlaczego i jaka była alternatywa. Zaznacz decyzje trudne do odwrócenia.
3. **Weryfikacja:** uruchomione polecenia i ich faktyczne wyniki. Wprost napisz, czego nie sprawdzono.
4. **Do sprawdzenia przez Ciebie:** konkretne miejsca (plik i wiersz, polecenie lub adres w przeglądarce) i jaki wynik jest poprawny.
5. **Ryzyka i ograniczenia:** znane problemy i uproszczenia.
6. **Agenci:** kto pracował i co z jego raportu przyjęto lub odrzucono.
7. **Następny krok:** propozycja i pytania wymagające decyzji, z rekomendacją.

Punkty 1-4 i 7 są obowiązkowe, 5-6 pomiń, gdy nie ma o czym pisać. Przy małej zmianie wystarczy po jednym zdaniu na punkt. Raport nie zastępuje zgody na commit.

## Git

- Jeden branch na zadanie: `feat/zad1-symulator`. Inne prace: `chore/...`, `fix/...`, `docs/...`. Nowy branch wychodzi z aktualnego `main`.
- Jeden commit na krok. Nagłówek po polsku, do 72 znaków: `feat(zad1): wczytaj pliki CSV do PostgreSQL`. Typy: feat, fix, test, docs, refactor, chore, ci. Zakresy: zad1-zad6, claude, repo.
- Commit, push i PR wymagają zgody użytkownika za każdym razem. PR scala wyłącznie użytkownik.
- Dodawaj pliki po nazwie, nie przez `git add .`. Repozytorium na GitHubie jest publiczne.

## Agenci

O użyciu agentów decyduje zatwierdzony plan zadania: kto, kiedy, w tle czy nie. Zatwierdzenie planu jest prośbą użytkownika o uruchomienie wymienionych w nim agentów. Agenta spoza planu zaproponuj i poczekaj na zgodę.

- `implementator`: pisze jeden krok w osobnym worktree. Tylko dla kroków, które można robić równolegle.
- `recenzent`: niezależny przegląd zmian, bez edycji.
- `diagnosta`: szuka przyczyny uporczywego błędu, bez edycji.

Agent zaczyna bez kontekstu rozmowy, więc w poleceniu podaj zadanie, krok, pliki, decyzje z planu i oczekiwany wynik. Jego raport sprawdź samodzielnie: uruchom testy w głównym katalogu, zanim uznasz krok za gotowy.

## Zasady

- Kryteria oceny nie są znane, więc każdy element robimy z najwyższą starannością: obsłużone błędy, testy, sprawdzenie na działających kontenerach i kompletna dokumentacja. Nie odkładaj znanych braków bez zgody użytkownika.
- Najpierw prosta wersja spełniająca wymaganie. Rozszerzenia (np. model gwiazdy) tylko za zgodą użytkownika.
- Nowa biblioteka, obraz lub usługa wymaga zatwierdzonego planu albo zgody. Bibliotekę dodaj do grupy kontenera, który jej używa: `uv add --group simulator <nazwa>`.
- Polecenia usuwające wolumeny (`docker compose down -v`) kasują bazę, tematy Kafki i dane w MinIO. Uruchamiaj je tylko za zgodą.
- Hasła są tylko w `.env`, którego nie czytasz. Nowe zmienne dopisuj do `.env.example` i mów o nich użytkownikowi.
- Podawaj faktyczne wyniki poleceń. Pominięty krok nazwij pominiętym.
- Gdy wymagania są niejasne lub plan przestaje pasować, zapytaj zamiast zgadywać.
- Hook `.claude/hooks/straznik.py` pilnuje części tych zasad. Po blokadzie nie szukaj obejścia: zmień podejście albo zapytaj.
