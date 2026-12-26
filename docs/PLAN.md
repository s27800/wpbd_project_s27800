# Plan prac

Zadania wykonujemy po kolei, bo każde korzysta z poprzedniego. Jeden krok to jedna sprawdzona zmiana i jeden commit, a jedno zadanie to jeden branch i jeden PR.

Szczegóły (pliki, decyzje, testy) powstają na początku każdego zadania w `docs/plany/zadN.md` przez `/plan-zadania N`. Podział na kroki może się wtedy zmienić. Krok odhaczamy po sprawdzeniu i akceptacji.

Pełne wymagania: [WYMAGANIA.md](WYMAGANIA.md). Konfiguracja usług: [NOTATKI_TECHNICZNE.md](NOTATKI_TECHNICZNE.md).

## 0. Przygotowanie

- [x] 0.1 Wymagania, temat (hurtownia części samochodowych) i format AVRO
- [x] 0.2 Struktura projektu, środowisko Python i konfiguracja Claude
- [x] 0.3 Naprawa hooka strażnika i jego testów
- [x] 0.4 Ustalenia dotyczące sposobu pracy (sekcja 7 w `WYMAGANIA.md`)
- [x] 0.5 Commit struktury i pierwszy push na GitHub
- [x] 0.6 Plik `.env` z `.env.example` i uruchomiony Docker Desktop

## 1. Symulacja procesu biznesowego

Branch: `feat/zad1-symulator`

- [x] 1.1 Trzy pliki CSV ze spójnymi danymi: klienci, części, zamówienia
- [x] 1.2 `docker-compose.yml` z PostgreSQL: wolumen, sieć, healthcheck, replikacja logiczna
- [ ] 1.3 Tworzenie tabel na podstawie CSV: typy kolumn, klucze główne i obce
- [ ] 1.4 Import danych, który można bezpiecznie powtórzyć
- [ ] 1.5 Symulacja sprzedaży: nowe zamówienia, zmiany statusów, cen i stanów, usunięcia
- [ ] 1.6 Symulator jako kontener, który czeka na gotową bazę

**Gotowe, gdy:** po `docker compose up` w bazie są trzy wypełnione tabele, a zamówień przybywa. Ponowny start nie powiela danych z CSV.

## 2. Debezium

Branch: `feat/zad2-debezium`

Debezium wysyła dane do Kafki, więc Kafka i Schema Registry muszą powstać już tutaj, choć formalnie należą do zadania 3.

- [ ] 2.1 Kafka (jeden węzeł, dwa listenery, wolumen) i Schema Registry
- [ ] 2.2 Własny obraz Kafka Connect: Debezium z konwerterami AVRO
- [ ] 2.3 Konfiguracja konektora dla trzech tabel, bez hasła w repozytorium
- [ ] 2.4 Automatyczna rejestracja konektora przy starcie
- [ ] 2.5 Test: dodanie, zmiana i usunięcie wiersza trafiają do Kafki

**Gotowe, gdy:** konektor i jego task mają stan `RUNNING`, a w Schema Registry są schematy trzech tabel.

## 3. Kafka, Schema Registry i konsument

Branch: `feat/zad3-konsument`

- [ ] 3.1 Konsument dekodujący AVRO ze schematem z rejestru
- [ ] 3.2 Czytelny wydruk zdarzeń: tabela, typ operacji, wartości przed zmianą i po niej
- [ ] 3.3 Konsument jako kontener
- [ ] 3.4 Kafka UI do podglądu tematów (opcjonalnie)

**Gotowe, gdy:** konsument pokazuje zdarzenia `c`, `u` i `d` z danymi zgodnymi z PostgreSQL.

## 4. Spark

Branch: `feat/zad4-spark`

- [ ] 4.1 Obraz Sparka z potrzebnymi jarami i usługa w `docker-compose.yml`
- [ ] 4.2 Odczyt strumieni z Kafki i deserializacja AVRO
- [ ] 4.3 Transformacje z testami: rozpakowanie zdarzenia, typy, wartość zamówienia
- [ ] 4.4 Uruchomiony job z podglądem wyniku na konsoli

**Gotowe, gdy:** log Sparka na bieżąco pokazuje przetworzone zamówienia z poprawną wartością.

## 5. MinIO i Delta Lake

Branch: `feat/zad5-delta`

- [ ] 5.1 Obraz MinIO zbudowany z oficjalnego kodu źródłowego, usługa w `docker-compose.yml`
- [ ] 5.2 Automatyczne tworzenie bucketu i dostęp Sparka przez `s3a`
- [ ] 5.3 Warstwa `bronze`: pełna historia zmian w formacie Delta
- [ ] 5.4 Warstwa `silver`: aktualny stan tabel przez `MERGE`, z obsługą usunięć
- [ ] 5.5 Skrypt odczytu i dokumentacja pobierania danych z MinIO

**Gotowe, gdy:** tabele `silver` mają te same dane co PostgreSQL po zatrzymaniu symulatora.

## 6. Automatyzacja i niezawodność

Branch: `feat/zad6-niezawodnosc`

- [ ] 6.1 Przegląd wszystkich usług: healthchecki, kolejność startu, `restart`, wolumeny, sieć
- [ ] 6.2 Test awarii: restart Kafki, Connect, Sparka i bazy bez utraty i powielenia danych
- [ ] 6.3 Test startu od zera na czystych wolumenach, jednym poleceniem
- [ ] 6.4 Pełna dokumentacja wdrożenia i rozwiązywania problemów w `README.md`

**Gotowe, gdy:** osoba, która nie zna projektu, uruchomi go wyłącznie na podstawie `README.md`.

## 7. Oddanie

- [ ] 7.1 Wszystkie punkty w `WYMAGANIA.md` oznaczone jako spełnione i potwierdzone
- [ ] 7.2 Scenariusz pokazu: zmiana w bazie widoczna kolejno w Kafce, Sparku i MinIO
- [ ] 7.3 Powtórka pojęć do obrony projektu
- [ ] 7.4 Oddanie projektu

## Rozszerzenia (niewymagane)

Tylko jeśli zostanie czas, po zadaniu 6:

- model gwiazdy: `dim_customer`, `dim_part`, `dim_date`, `fact_orders`,
- zestawienia: sprzedaż według kategorii i marki auta, części z niskim stanem.
