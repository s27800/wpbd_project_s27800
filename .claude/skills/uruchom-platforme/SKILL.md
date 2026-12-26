---
name: uruchom-platforme
description: Uruchamia platformę w Dockerze i sprawdza przepływ danych od PostgreSQL do MinIO na tylu usługach, ile już istnieje. Używaj po zmianach w kontenerach, konektorze, konsumencie lub jobach Spark oraz gdy użytkownik chce zobaczyć działający projekt.
argument-hint: "[od-zera, opcjonalnie]"
---

Tryb: $ARGUMENTS

1. **Warunki.** `docker info` musi działać; w innym razie poproś o uruchomienie Docker Desktop. Sprawdź przez `ls -a`, czy istnieje `.env`. Jeśli go nie ma, poproś użytkownika o `cp .env.example .env`.
2. **Start.** `docker compose config --quiet`, potem `docker compose up -d --build`, w tle, bo pierwsze pobranie obrazów trwa. W trybie `od-zera` najpierw `docker compose down -v`; usuwa to wszystkie dane, więc hook zapyta o zgodę.
3. **Usługi.** `docker compose ps -a`: usługi stałe mają stan `healthy`, jednorazowe zakończyły się kodem 0. Przy problemie zacznij od `docker compose logs <usługa> --tail 100`.
4. **Przepływ.** Sprawdź po kolei te etapy, które już istnieją:
   - PostgreSQL: tabele mają wiersze, a symulator dodaje kolejne,
   - Debezium: konektor i jego task mają stan `RUNNING`,
   - Schema Registry: są zarejestrowane schematy tabel,
   - Kafka: konsument dekoduje zdarzenia `c`, `u` i `d`,
   - Spark: zapytania strumieniowe działają, log nie zawiera błędów,
   - MinIO: tabele Delta istnieją, a ich odczyt zgadza się z PostgreSQL.
5. **Awaria,** gdy zmiana dotyczy niezawodności: zrestartuj usługę i potwierdź, że danych nie ubyło ani się nie powieliły.
6. Podaj wynik każdego etapu z liczbami i adresy interfejsów w przeglądarce. Etapy nieistniejące nazwij pominiętymi. Kontenery zostaw uruchomione, chyba że użytkownik chce inaczej.
