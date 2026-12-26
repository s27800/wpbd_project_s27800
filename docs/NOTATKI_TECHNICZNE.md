# Notatki techniczne

Konfiguracja usług i najważniejsze pojęcia, uporządkowane według zadań. Powody części ustawień opisuje sekcja „Pułapki” w [WYMAGANIA.md](WYMAGANIA.md).

Sprawdzona jest dotąd tylko część o PostgreSQL. Pozostałe ustawienia **nie były jeszcze uruchamiane** i są punktem wyjścia do planów zadań.

## PostgreSQL z replikacją logiczną (zadania 1 i 2)

- Parametry serwera: `wal_level=logical`, `max_wal_senders=10`, `max_replication_slots=10`, podane w `command` kontenera.
- Healthcheck: `pg_isready -h 127.0.0.1 -U <użytkownik> -d <baza>`. Przy pierwszym starcie obraz uruchamia na chwilę tymczasowy serwer dostępny tylko przez gniazdo uniksowe. Bez `-h` healthcheck uznałby go za gotową bazę.
- Dane: `/var/lib/postgresql/data` na wolumenie.
- Kolumny tabel wynikają z plików CSV. Symulator porównuje je przy starcie, więc kolumna dopisana ręcznie w bazie (np. `updated_at`) zatrzyma go z błędem. Nową kolumnę trzeba dodać do CSV.
- Każda tabela potrzebuje klucza głównego. Debezium robi z niego klucz wiadomości, a przy usunięciu domyślnie przekazuje w `before` tylko ten klucz. Pełny poprzedni wiersz daje `ALTER TABLE ... REPLICA IDENTITY FULL`.
- Do rozstrzygnięcia w planie zadania 2:
  - Czy ustawić `REPLICA IDENTITY FULL`. Bez tego pozostałe kolumny `before` przy usunięciu mogą dostać wartości zastępcze (`0`, pusty tekst), co trzeba sprawdzić na działającym konektorze. Polecenie musi być osobne i powtarzalne, bo symulator pomija istniejące tabele.
  - Czy ustawić `max_slot_wal_keep_size`. Domyślnie nie ma limitu, więc zatrzymany konektor pozwoli dziennikowi WAL rosnąć aż do zapełnienia dysku.

## Kafka Connect i Debezium (zadanie 2)

Zmienne kontenera Connect (REST API na porcie 8083):

| Zmienna | Wartość |
|---|---|
| `BOOTSTRAP_SERVERS` | `kafka:29092` |
| `GROUP_ID` | `connect-cluster` |
| `CONFIG_STORAGE_TOPIC`, `OFFSET_STORAGE_TOPIC`, `STATUS_STORAGE_TOPIC` | `connect-configs`, `connect-offsets`, `connect-status` |
| `KEY_CONVERTER`, `VALUE_CONVERTER` | `io.confluent.connect.avro.AvroConverter` |
| `CONNECT_KEY_CONVERTER_SCHEMA_REGISTRY_URL`, `CONNECT_VALUE_CONVERTER_SCHEMA_REGISTRY_URL` | adres Schema Registry |

Ustawienia konektora PostgreSQL:

| Klucz | Wartość | Znaczenie |
|---|---|---|
| `connector.class` | `io.debezium.connector.postgresql.PostgresConnector` | |
| `tasks.max` | `1` | |
| `database.hostname`, `.port`, `.user`, `.password`, `.dbname` | dane kontenera PostgreSQL | port wewnętrzny 5432, nie 5434 |
| `topic.prefix` | np. `pg` | temat ma nazwę `<prefix>.<schemat>.<tabela>` |
| `schema.include.list`, `table.include.list` | schemat i trzy tabele | ogranicza przechwytywanie |
| `publication.autocreate.mode` | `filtered` | publikacja tylko dla wybranych tabel |
| `slot.name` | np. `pg_slot_autoparts` | slot replikacji, jeden na konektor |
| `plugin.name` | `pgoutput` | wbudowany w PostgreSQL, więc obraz bazy nie wymaga dodatków |
| `decimal.handling.mode` | `string` | kwoty jako tekst, bez utraty dokładności |
| `time.precision.mode` | `adaptive_time_microseconds` | |
| `tombstones.on.delete` | `false` | bez pustej wiadomości po usunięciu |
| `heartbeat.interval.ms`, `poll.interval.ms` | `3000`, `1000` | |

Obsługa przez REST:

```bash
curl -s http://localhost:8083/connectors                  # lista
curl -s http://localhost:8083/connectors/<nazwa>/status   # konektor i task mają mieć stan RUNNING
```

Rejestracja: `POST /connectors` z polami `name` i `config`. `PUT /connectors/<nazwa>/config` z samą konfiguracją można bezpiecznie powtarzać, więc lepiej pasuje do automatycznego startu.

Zdarzenie Debezium:

| Pole | Znaczenie |
|---|---|
| `before`, `after` | wiersz przed zmianą i po niej; `before` jest puste przy dodaniu, `after` przy usunięciu |
| `op` | `c` dodanie, `u` zmiana, `d` usunięcie, `r` odczyt początkowy (snapshot) |
| `source` | baza, schemat, tabela i `lsn`, czyli pozycja w dzienniku PostgreSQL |
| `ts_ms` | czas przetworzenia zdarzenia |

## Kafka i Schema Registry (zadanie 3)

Jeden węzeł w trybie KRaft, czyli bez ZooKeepera:

| Zmienna | Wartość |
|---|---|
| `KAFKA_NODE_ID` | `1` |
| `KAFKA_PROCESS_ROLES` | `broker,controller` |
| `KAFKA_CONTROLLER_QUORUM_VOTERS` | `1@kafka:9093` |
| `KAFKA_LISTENERS` | `INTERNAL://:29092,EXTERNAL://:9092,CONTROLLER://:9093` |
| `KAFKA_ADVERTISED_LISTENERS` | `INTERNAL://kafka:29092,EXTERNAL://localhost:9092` |
| `KAFKA_LISTENER_SECURITY_PROTOCOL_MAP` | `INTERNAL:PLAINTEXT,EXTERNAL:PLAINTEXT,CONTROLLER:PLAINTEXT` |
| `KAFKA_INTER_BROKER_LISTENER_NAME` | `INTERNAL` |
| `KAFKA_CONTROLLER_LISTENER_NAMES` | `CONTROLLER` |
| `KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR`, `KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR`, `KAFKA_TRANSACTION_STATE_LOG_MIN_ISR` | `1` |
| `KAFKA_AUTO_CREATE_TOPICS_ENABLE` | `true`, żeby Connect i Debezium same tworzyły tematy |
| `KAFKA_LOG_DIRS` | `/var/lib/kafka/data`, na wolumenie |
| `CLUSTER_ID` | stały identyfikator, wymagany przez obraz Confluent |

- W obrazie Confluent narzędzia nie mają rozszerzenia `.sh`: `kafka-topics --bootstrap-server kafka:29092 --list`. Lista tematów nadaje się też na healthcheck.
- Schema Registry: `SCHEMA_REGISTRY_HOST_NAME`, `SCHEMA_REGISTRY_LISTENERS=http://0.0.0.0:8081`, `SCHEMA_REGISTRY_KAFKASTORE_BOOTSTRAP_SERVERS=kafka:29092`.
- Konsument: `group.id`, `auto.offset.reset=earliest`, dekodowanie przez `AvroDeserializer` z `confluent-kafka`.
- Kafka UI: `KAFKA_CLUSTERS_0_NAME`, `KAFKA_CLUSTERS_0_BOOTSTRAPSERVERS`, `KAFKA_CLUSTERS_0_SCHEMAREGISTRY`. Nie jest wymagane, ale ułatwia pokazanie projektu.

## Spark Structured Streaming (zadanie 4)

- Źródło: `readStream.format("kafka")` z opcjami `kafka.bootstrap.servers`, `subscribe` i `startingOffsets=earliest`.
- Wiadomość jest w kolumnie binarnej `value`, a czas jej zapisu w Kafce w `timestamp`.
- Zapis: `writeStream` z `outputMode("append")`, `trigger(processingTime="5 seconds")` i opcją `checkpointLocation`.
- Checkpoint pamięta przetworzone offsety, więc po restarcie Spark kontynuuje pracę. Nie usuwaj go częściowo: po zmianie schematu lub trybu zapisu wyczyść razem checkpoint i tabelę.
- Kilka strumieni w jednym jobie: `spark.streams.awaitAnyTermination()` zauważy awarię dowolnego z nich.
- Ujście `console` przydaje się tylko do podglądu w trakcie pracy.
- Wystarczy jeden kontener z `--master local[*]`. Alternatywa to osobny master (7077) i worker (`SPARK_WORKER_CORES`, `SPARK_WORKER_MEMORY`). Rozstrzygnie to plan zadania 4.

## MinIO i Delta Lake (zadanie 5)

- MinIO: polecenie `server /data --console-address ":9001"`, API na porcie 9000, konsola w przeglądarce na 9001, dane w `/data` na wolumenie. Login i hasło: `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`.
- Bucket tworzy przy starcie jednorazowy kontener.

Ustawienia Sparka:

| Klucz | Wartość |
|---|---|
| `spark.hadoop.fs.s3a.endpoint` | `http://minio:9000` |
| `spark.hadoop.fs.s3a.access.key`, `spark.hadoop.fs.s3a.secret.key` | dane logowania MinIO |
| `spark.hadoop.fs.s3a.path.style.access` | `true` |
| `spark.hadoop.fs.s3a.connection.ssl.enabled` | `false` |
| `spark.sql.extensions` | `io.delta.sql.DeltaSparkSessionExtension` |
| `spark.sql.catalog.spark_catalog` | `org.apache.spark.sql.delta.catalog.DeltaCatalog` |

- Ścieżki mają postać `s3a://<bucket>/<warstwa>/<tabela>`, a format zapisu to `delta`.

### Model gwiazdy (rozszerzenie, niewymagane)

| Tabela | Zawartość |
|---|---|
| `dim_customer` | klucz klienta, nazwa, e-mail małymi literami, bez duplikatów |
| `dim_part` | klucz części, nazwa, kategoria, producent, marka auta |
| `dim_date` | `date_key` w formacie `yyyyMMdd` jako liczba, data, rok, miesiąc |
| `fact_orders` | numer zamówienia, klucze wymiarów, ilość, wartość, czas |

Fakty łączy się z wymiarami przez `left join`, żeby zamówienie bez pasującego wymiaru nie zniknęło.

## Typowe problemy

| Objaw | Co sprawdzić |
|---|---|
| Konektor nie startuje | `wal_level=logical`, dane logowania, zajęty slot replikacji |
| Brak zdarzeń | stan `RUNNING` konektora i tasku, nazwa tematu, czy zmiana nastąpiła w obserwowanej tabeli |
| Brak tematu | `KAFKA_AUTO_CREATE_TOPICS_ENABLE=true` |
| Spark nie widzi Kafki | wspólna sieć Docker i adres `kafka:29092` |
| Spark nie znajduje źródła `kafka` lub `avro` | brak jara w obrazie albo zła wersja |
