# Plan zadania 1: symulacja procesu biznesowego

Status: zatwierdzony 2026-12-26
Branch: `feat/zad1-symulator`

## Cel

Baza PostgreSQL w Dockerze, do której symulator hurtowni części samochodowych wczytuje trzy pliki CSV, a potem na bieżąco tworzy i zmienia zamówienia. To źródło danych dla wszystkich kolejnych zadań: Debezium w zadaniu 2 będzie śledzić właśnie te tabele, więc typy kolumn i klucze ustalone tutaj przejdą dalej do schematów AVRO.

## Kroki

| Krok | Pliki | Zależy od | Efekt | Spełnia wymaganie |
|---|---|---|---|---|
| 1.1 | `data/*.csv`, `tests/zad1/test_data.py` | brak | Trzy spójne pliki: 50 klientów, 100 części, 200 zamówień | przygotowuje dane do odczytu |
| 1.2 | `docker-compose.yml`, `scripts/testy.py`, `tests/zad1/` | brak | Działający PostgreSQL z replikacją logiczną; testy integracyjne łączą się z bazą | PostgreSQL w `docker-compose.yml` |
| 1.3 | `simulator/csv_schema.py`, testy | 1.1 | Odczyt CSV, rozpoznanie typów i kluczy, wygenerowane `CREATE TABLE` | odczyt trzech CSV; dynamiczne tworzenie tabel |
| 1.4 | `simulator/loader.py`, testy | 1.2, 1.3 | Utworzone i wypełnione tabele; ponowny import niczego nie zmienia | wstawianie danych |
| 1.5 | `simulator/simulation.py`, testy | 1.4 | Zdarzenia sprzedażowe, każde w osobnej transakcji | wymóg symulacji procesu |
| 1.6 | `simulator/main.py`, `simulator/config.py`, `simulator/Dockerfile`, `.dockerignore`, `docker-compose.yml`, `README.md` | 1.5 | Symulator jako usługa; całość wstaje jednym poleceniem | całość zadania 1 |

Kroki wykonujemy po kolei. Po każdym: testy, przegląd użytkownika i osobny commit.

## Podejście

### 1.1 Dane

- Kolumny według tabeli w `docs/WYMAGANIA.md`. Nazwy klientów, części i miast po polsku, ze znakami diakrytycznymi. Wartości słownikowe (`status`, `customer_type`, `category`) po angielsku, bo korzysta z nich kod.
- Dane są fikcyjne. E-maile w domenie `example.com`.
- Czas w UTC z oznaczeniem strefy, np. `2026-10-05T08:15:00Z`. Kwoty z kropką i dwoma miejscami po przecinku.
- Pliki generuje jednorazowy skrypt poza repozytorium. Testy pilnują spójności: unikalne identyfikatory, istniejący klient i część w każdym zamówieniu, dodatnie ilości i ceny, dozwolone statusy.

### 1.2 PostgreSQL

- Obraz `postgres:15-alpine`, nazwany wolumen, wspólna sieć, `restart: unless-stopped`, limit pamięci, port hosta z `POSTGRES_PORT`.
- Replikacja logiczna od razu (`wal_level=logical`), choć wymaga jej dopiero zadanie 2. Dzięki temu baza nie będzie wtedy przebudowywana.
- Healthcheck `pg_isready` z `-h 127.0.0.1`. Bez tego podczas pierwszego startu zgłasza gotowość tymczasowego serwera, który zaraz potem się wyłącza.
- `scripts/testy.py --integracja` ma przekazywać testom zmienne z `.env`. Teraz tego nie robi, więc testy nie znałyby hasła.
- Sprawdzamy tu niewypróbowaną dotąd część `docs/NOTATKI_TECHNICZNE.md` dotyczącą PostgreSQL.

### 1.3 Rozpoznawanie struktury

- Nazwa pliku to nazwa tabeli, nagłówek to kolumny.
- Typ wynika ze wszystkich wartości kolumny, w kolejności: liczba całkowita (`BIGINT`), kwota (`NUMERIC`), czas (`TIMESTAMPTZ`), inaczej `TEXT`. Wartość z zerem na początku (np. numer katalogowy `0986`) pozostaje tekstem.
- Kolumna bez pustych wartości dostaje `NOT NULL`.
- Klucz główny: pierwsza kolumna, jeśli kończy się na `_id`, a wartości są unikalne. Liczbowy klucz jest `IDENTITY`, żeby baza sama nadawała numery nowym zamówieniom.
- Klucz obcy: kolumna o nazwie klucza głównego innej tabeli. Z tego wynika też kolejność tworzenia tabel.
- Błędny plik (pusty, bez klucza, z powtórzoną kolumną lub wierszem o złej długości) przerywa pracę komunikatem z nazwą pliku.

### 1.4 Import

- Tworzenie i wypełnianie wszystkich tabel to jedna transakcja: albo powstaje komplet, albo nic.
- Jeśli tabele już istnieją, import jest pomijany. `ON CONFLICT DO NOTHING` nie wystarczy, bo po restarcie przywróciłby zamówienia usunięte przez symulację.
- Jeśli istnieje tylko część tabel lub ich kolumny nie zgadzają się z CSV, symulator zgłasza błąd zamiast zgadywać.
- Po imporcie licznik identyfikatorów jest ustawiany za największą wartością z pliku.

### 1.5 Symulacja

| Zdarzenie | Udział | Działanie | Operacja CDC |
|---|---|---|---|
| Nowe zamówienie | 22% | dodaje zamówienie i zmniejsza stan magazynowy | `c`, `u` |
| Zmiana statusu | 60% | `new` → `paid` → `shipped` → `delivered` | `u` |
| Anulowanie | 5% | tylko `new` lub `paid`; oddaje towar do magazynu | `u` |
| Zmiana ceny części | 5% | do 5% w górę lub w dół; stare zamówienia zachowują swoją cenę | `u` |
| Dostawa | 5% | uzupełnia części o niskim stanie | `u` |
| Usunięcie zamówienia | 3% | tylko anulowane | `d` |

- Zamówienie wymaga trzech zmian statusu. Przy pierwotnych proporcjach (45%, 35%, 7%) próba pokazała stały przyrost niezrealizowanych zamówień, dlatego użytkownik zatwierdził zmianę 2026-12-26.
- Stan magazynowy nigdy nie spada poniżej zera. Gdy zdarzenie jest niemożliwe (np. brak anulowanych zamówień), symulator wykonuje inne.
- Losowość pochodzi z przekazanego generatora, więc testy są powtarzalne.

### 1.6 Kontener

- `python:3.11-slim-bookworm`, `uv` w wersji 0.14.0, tylko grupa `simulator`, użytkownik bez uprawnień administratora. Kontekst budowania to katalog główny (tam jest `uv.lock`), dlatego potrzebny jest `.dockerignore` wykluczający `.env`, `.git` i `.venv`.
- Tempo: jedno zdarzenie co 2 sekundy. Zmienia je `SIMULATION_INTERVAL_SECONDS`, z wartością domyślną w `docker-compose.yml`, więc istniejący `.env` nie wymaga zmian.
- W kontenerze symulator łączy się z `postgres:5432`. `POSTGRES_PORT` z `.env` dotyczy tylko hosta.
- Po zerwaniu połączenia ponawia próby z limitem, a po jego przekroczeniu kończy się błędem i Docker uruchamia go od nowa. Na `docker compose stop` kończy bieżącą transakcję i zamyka się od razu.
- Healthcheck sprawdza, czy symulator niedawno wykonał zdarzenie, a nie tylko czy proces istnieje.

## Ryzyka

| Ryzyko | Zabezpieczenie |
|---|---|
| Źle rozpoznany typ przeniesie się do schematów AVRO i Sparka | Testy typów na danych granicznych, sprawdzenie typów w działającej bazie, recenzja |
| Testy integracyjne zmienią dane działającej platformy | Każdy przebieg tworzy własną tymczasową bazę i ją usuwa |
| Restart w trakcie zdarzenia rozjedzie zamówienia ze stanem magazynowym | Jedno zdarzenie to jedna transakcja; test z przerwaniem |

## Agenci

| Moment | Agent | Zadanie | W tle? | Na co czeka / kto czeka na wynik | Dlaczego agent |
|---|---|---|---|---|---|
| Po kroku 1.6, przed PR-em | `recenzent` | Przegląd całego zadania; szczególnie rozpoznawanie typów, transakcje, ponowny start i Dockerfile | nie | Czeka na kroki 1.1-1.6; PR czeka na raport | Niezależne spojrzenie na kod, na którym opierają się zadania 2-5 |
| Tylko po dwóch nieudanych próbach naprawy tego samego błędu | `diagnosta` | Przyczyna błędu z dowodem | nie | Krok czeka na diagnozę | Świeże spojrzenie, gdy własne hipotezy zawiodły |

`implementator` nie jest potrzebny. Niezależne są tylko kroki 1.1 i 1.2, oba niewielkie. Pozostałe zależą od siebie po kolei, a kroki 1.4-1.6 wymagają bazy, której agent w worktree nie może uruchamiać.

## Weryfikacja

- **Po każdym kroku:** `py -3 scripts/testy.py` i `--lint`, a od kroku 1.2 także `--integracja --zad 1`.
- **Typy i klucze (1.4):** odczyt struktury z działającej bazy zgadza się z oczekiwaną: kwoty `NUMERIC`, czas `TIMESTAMPTZ`, trzy klucze główne, dwa obce.
- **Start od zera (1.6):** po `docker compose up -d --build` na nowych wolumenach obie usługi są `healthy`, tabele mają co najmniej 50, 100 i około 200 wierszy, a po minucie zamówień przybywa.
- **Ponowny start (1.6):** restart symulatora i bazy nie przywraca usuniętych zamówień i nie powiela danych.
- **Spójność (1.6):** po kilku minutach żaden stan magazynowy nie jest ujemny, a każde zamówienie ma klienta i część.

Test od zera usuwa wolumen bazy, więc wykonam go za osobną zgodą.

## Decyzje użytkownika

Podjęte 2026-12-26:

1. **Marki w danych.** Prawdziwe marki aut (np. Skoda, Toyota), ale fikcyjni producenci części, numery katalogowe i ceny. Dane wyglądają wiarygodnie, a nikomu nie przypisujemy zmyślonej oferty.
2. **Zachowanie po restarcie.** Symulacja kontynuuje od bieżącego stanu bazy. Ponowne wczytywanie CSV dałoby przy Debezium falę sztucznych usunięć i dodań.
