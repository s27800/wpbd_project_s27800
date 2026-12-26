---
paths:
  - "docker-compose*.yml"
  - "**/Dockerfile"
  - "connect/**"
  - ".env.example"
---

# Docker, Kafka i Debezium

- Całość ma wstawać jednym `docker compose up -d --build`, bez ręcznych kroków. Rejestrację konektora i tworzenie bucketu wykonują jednorazowe kontenery, które można bezpiecznie uruchomić ponownie.
- Każda usługa długo działająca ma `healthcheck` i `restart: unless-stopped`. Zależności: `depends_on` z `condition: service_healthy` lub `service_completed_successfully`.
- Obrazy mają konkretne tagi z tabeli „Wersje” w `CLAUDE.md`.
- Hasła tylko przez `${ZMIENNA}` z `.env`. Każda zmienna jest też w `.env.example`. Ustawienie, które nie jest hasłem, dostaje w Compose wartość domyślną (`${ZMIENNA:-2}`), bo istniejący `.env` użytkownika go nie ma.
- Kafka ma dwa listenery: wewnętrzny `kafka:29092` dla kontenerów i `localhost:9092` dla hosta. Tematy leżą na wolumenie wskazanym w `KAFKA_LOG_DIRS`.
- Healthcheck sprawdza wynik pracy, a nie samo działanie procesu. Docker nie restartuje kontenera w stanie `unhealthy`, więc każde czekanie na inną usługę ma limit czasu, po którym program ponawia próbę albo kończy się błędem.
- Porty na hoście, wystawione tylko na `127.0.0.1`: PostgreSQL 5434, Kafka 9092, Schema Registry 8081, Kafka Connect 8083, MinIO 9000 i 9001. Interfejsy Kafka UI i Sparka dostają inne wolne porty.
- Konfiguracja konektora to czysty JSON, bez komentarzy. Hasło bazy nie może trafić do repo.
- Obraz Connect trzeba uzupełnić o konwertery AVRO Confluent.
- Kontekstem budowania jest katalog główny, bo tam jest `uv.lock`. `.dockerignore` przepuszcza tylko wymienione pliki, więc nowy folder trzeba do niego dopisać.
- Dockerfile z kodem Python instaluje swoją grupę: `uv sync --frozen --only-group <grupa>`.
- `docker compose build -q` zatrzymuje się na pytaniu o uprawnienia, a bez `-q` działa. Przerwane `docker compose run --rm` zostawia działający kontener, więc po próbie sprawdź `docker ps`.
