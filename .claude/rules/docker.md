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
- Hasła tylko przez `${ZMIENNA}` z `.env`. Każda zmienna jest też w `.env.example`.
- Kafka ma dwa listenery: wewnętrzny `kafka:29092` dla kontenerów i `localhost:9092` dla hosta. Tematy leżą na wolumenie wskazanym w `KAFKA_LOG_DIRS`.
- Porty na hoście: PostgreSQL 5433, Kafka 9092, Schema Registry 8081, Kafka Connect 8083, MinIO 9000 i 9001. Interfejsy Kafka UI i Sparka dostają inne wolne porty.
- Konfiguracja konektora to czysty JSON, bez komentarzy. Hasło bazy nie może trafić do repo.
- Obraz Connect trzeba uzupełnić o konwertery AVRO Confluent.
- Dockerfile z kodem Python instaluje swoją grupę: `uv sync --frozen --only-group <grupa>`.
