# Mini Data Platform: wymagania projektu

Wymagania, ustalone rozwiązania i znane pułapki. Rozwiązania, które nie są wymogiem, są oznaczone jako **propozycja**.

## 1. Cel i tematyka

Projekt semestralny z przetwarzania dużych zbiorów danych. Należy zbudować małą platformę danych w kontenerach Docker, która:

1. symuluje proces biznesowy i zapisuje jego dane w PostgreSQL,
2. przechwytuje zmiany w bazie przez Debezium (CDC, Change Data Capture),
3. przesyła je strumieniowo przez Apache Kafka,
4. przetwarza je w Apache Spark (Structured Streaming),
5. zapisuje wynik w MinIO w formacie Delta Lake.

Dziedzina biznesowa jest dowolna, ale dane startowe muszą pochodzić z trzech plików CSV.

## 2. Architektura

```text
System biznesowy (Python) -> PostgreSQL -> Debezium -> Kafka (1 węzeł) -> Spark (1 węzeł) -> MinIO (Delta)
                                              |          |                   |
                                              +--- Schema Registry ----------+
```

- Wszystkie elementy działają w Dockerze, **także skrypt symulujący system biznesowy**.
- Kafka i Spark działają jako pojedyncze węzły.
- Schema Registry przechowuje schematy wiadomości dla Debezium, konsumenta i Sparka.

## 3. Wymagania według zadań

### Zadanie 1: symulacja procesu biznesowego

Zagadnienia: skrypt symulujący proces biznesowy, odczyt CSV, dynamiczne tworzenie tabel, zapis do PostgreSQL.

- [ ] Skrypt Python czyta trzy pliki CSV.
- [ ] Skrypt dynamicznie tworzy tabele w PostgreSQL (struktura wynika z plików, a nie z ręcznie napisanego DDL).
- [ ] Skrypt wstawia dane do PostgreSQL.
- [x] PostgreSQL jest w `docker-compose.yml`.

### Zadanie 2: Debezium

Zagadnienia: śledzenie zmian w PostgreSQL przez Debezium, Debezium jako konektor Kafki, serializacja AVRO lub JSON.

- [ ] Usługa Debezium (Kafka Connect) jest w `docker-compose.yml`.
- [x] PostgreSQL ma włączoną replikację logiczną (`wal_level=logical`).
- [ ] Wiadomości są w formacie AVRO lub JSON.
- [ ] Sprawdzono, że zmiany w PostgreSQL trafiają do Kafki.

### Zadanie 3: Kafka i Schema Registry

Zagadnienia: klaster Kafka w Dockerze, tematy z AVRO lub JSON, Schema Registry, konsument sprawdzający wiadomości.

- [ ] Kafka działa w `docker-compose.yml` i używa serializacji AVRO lub JSON.
- [ ] Schema Registry zarządza schematami AVRO lub JSON.
- [ ] Skrypt konsumenta odczytuje i dekoduje wiadomości.

### Zadanie 4: Spark

Zagadnienia: rola Sparka w przetwarzaniu dużych zbiorów danych, Structured Streaming z Kafką, deserializacja wiadomości, podstawowe transformacje.

- [ ] Kontener Spark jest w `docker-compose.yml`.
- [ ] Job Structured Streaming czyta i deserializuje wiadomości z Kafki.
- [ ] Job wykonuje podstawową transformację danych.

### Zadanie 5: MinIO i Delta Lake

Zagadnienia: MinIO jako magazyn obiektów zgodny z S3, zapis DataFrame w formacie Delta, dostęp Sparka do MinIO.

- [ ] MinIO jest w `docker-compose.yml` i jest dostępne dla Sparka.
- [ ] Job Spark zapisuje przetworzone dane do MinIO w formacie Delta.
- [ ] Dokumentacja opisuje, jak odczytać dane z MinIO.

### Zadanie 6: automatyzacja i niezawodność

Zagadnienia: automatyzacja wdrożenia, wolumeny i sieci Docker, obsługa awarii i spójność danych.

- [ ] `docker-compose.yml` uruchamia automatycznie wszystkie usługi.
- [ ] Usługi korzystają z wolumenów i sieci Docker.
- [ ] Rozwiązanie obsługuje awarie i zachowuje spójność danych.
- [ ] Dokumentacja opisuje wdrożenie od zera.

## 4. Co trzeba oddać

| Element | Zadania |
|---|---|
| `docker-compose.yml` ze wszystkimi usługami | 1–6 |
| Trzy pliki CSV i skrypt symulatora | 1 |
| Konfiguracja konektora Debezium | 2 |
| Skrypt konsumenta Kafka | 3 |
| Job Spark: Kafka → transformacja → Delta w MinIO | 4, 5 |
| Dokumentacja: wdrożenie od zera i odczyt danych z MinIO | 5, 6 |

## 5. Temat i rozwiązania

Temat i format AVRO są ustalone (2026-12-26). Pozostałe rozwiązania to propozycje, które rozstrzygną plany zadań.

**Temat: hurtownia części samochodowych.** Klienci (warsztaty i osoby prywatne) zamawiają części, a zmiany statusów zamówień, cen i stanów magazynowych dają naturalne zdarzenia dla CDC.

| Plik CSV | Przykładowe kolumny |
|---|---|
| `customers.csv` | `customer_id`, `name`, `customer_type` (warsztat lub osoba prywatna), `email`, `city` |
| `parts.csv` | `part_id`, `part_number`, `name`, `category`, `manufacturer`, `car_brand`, `car_model`, `price`, `stock_quantity` |
| `orders.csv` | `order_id`, `customer_id`, `part_id`, `quantity`, `unit_price`, `status`, `order_timestamp` |

| Decyzja | Propozycja | Uzasadnienie |
|---|---|---|
| Symulacja | Po imporcie CSV skrypt dodaje zamówienia, zmienia ich statusy, ceny i stany części, a czasem usuwa zamówienie | Pokazuje wszystkie typy zdarzeń CDC: `c`, `u`, `d` |
| Format (ustalone) | AVRO i Confluent Schema Registry | Małe wiadomości, a zgodności schematów pilnuje wymagany i tak rejestr |
| Transformacja | Rozpakowanie zdarzenia Debezium, rzutowanie typów, wartość zamówienia (`quantity * unit_price`) | Spełnia wymóg podstawowej transformacji |
| Warstwy w MinIO | `bronze`: historia zmian, `silver`: stan aktualny (Delta `MERGE`) | Historia pozwala odtworzyć dane, a stan aktualny jest gotowy do analiz |
| Spójność | Checkpointy Sparka w MinIO, `MERGE` po kluczu, healthchecki, `restart` | Ponowione zdarzenie nie tworzy duplikatu |
| Automatyzacja | Osobne kontenery rejestrujące konektor i tworzące bucket | `docker compose up -d --build` wystarcza do startu |

Model gwiazdy (`dim_customer`, `dim_part`, `dim_date`, `fact_orders`) **nie jest wymagany**. Może być rozszerzeniem.

## 6. Pułapki

1. **Oficjalny obraz MinIO jest niedostępny.** Repozytorium `minio/minio` zniknęło z Docker Hub (sprawdzone 2026-12-26). Oficjalne pliki binarne z `dl.min.io` też są wycofane. **Rekomendacja:** własny obraz zbudowany z oficjalnego kodu źródłowego `github.com/minio/minio`, tag `RELEASE.2025-10-15T17-29-55Z` (dostępny, budowanie jeszcze niesprawdzone). Gotowe obrazy zapasowe: `alpine/minio:RELEASE.2025-10-15T17-29-55Z`, `pgsty/minio:RELEASE.2026-08-04T00-00-00Z`, `cgr.dev/chainguard/minio:latest`. Nie są to oficjalne obrazy MinIO i nie były jeszcze uruchamiane w tym projekcie.
2. **Adres Kafki.** Broker, który ogłasza tylko `localhost:9092`, jest nieosiągalny dla innych kontenerów. Potrzebne są dwa listenery: wewnętrzny (`kafka:29092`) i zewnętrzny (`localhost:9092`).
3. **Schema Registry.** Zwykły `JsonConverter` w Kafka Connect omija rejestr schematów, więc nie spełnia zadania 3.
4. **Konwertery AVRO.** Obraz Debezium 2.7 nie zawiera konwerterów Confluent, trzeba je dodać we własnym Dockerfile.
5. **Nagłówek wiadomości.** Wiadomości ze Schema Registry mają na początku 5 bajtów, które trzeba odciąć przed `from_avro` w Sparku.
6. **Konfiguracja konektora** to czysty JSON, komentarze są niedozwolone.
7. **Wersje jarów.** Spark 3.5 używa Hadoop 3.3.4, więc `hadoop-aws` musi mieć tę samą wersję. Pełny zestaw jest w tabeli „Wersje” w `CLAUDE.md`.
8. **Python na Windowsie.** Spark 3.5 z Pythonem 3.12 kończy się błędem „Python worker exited unexpectedly”, a z 3.11 działa (sprawdzone lokalnie). Dlatego projekt używa 3.11.
9. **Trwałość Kafki.** Bez ustawienia `KAFKA_LOG_DIRS` na katalog wolumenu dane mogą zniknąć razem z kontenerem.
10. **Porty na hoście.** Schema Registry i interfejs workera Sparka domyślnie używają 8081, a lokalnie zainstalowany PostgreSQL zajmuje 5432.

## 7. Ustalenia

Decyzje z 2026-12-26:

| Kwestia | Ustalenie |
|---|---|
| Kryteria oceny i punktacja | Nieznane, więc wszystko wykonujemy z najwyższą starannością |
| Język | Kod po angielsku. Dokumentacja, komentarze, commity i PR-y po polsku |
| Temat | Dowolny, musi tylko spełniać wymagania |
| Magazyn danych | MinIO, bez zamiany na inny magazyn S3 |

## 8. Kolejność prac

Zadania i kroki po kolei opisuje [PLAN.md](PLAN.md), a konfigurację usług [NOTATKI_TECHNICZNE.md](NOTATKI_TECHNICZNE.md).
