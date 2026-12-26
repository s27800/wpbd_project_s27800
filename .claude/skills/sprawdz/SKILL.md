---
name: sprawdz
description: Sprawdza stan projektu, czyli spełnione wymagania, testy, lint i kontenery. Używaj, gdy użytkownik pyta, na czym stoimy lub czy wszystko działa, oraz przed commitem i PR-em.
argument-hint: "[numer zadania, opcjonalnie]"
---

Zakres: $ARGUMENTS (puste oznacza cały projekt).

Uruchom równolegle, w jednej wiadomości:
- `git status --short --branch`
- `py -3 scripts/testy.py --stan`
- `py -3 scripts/testy.py`, z `--zad N`, jeśli podano zadanie
- `py -3 scripts/testy.py --lint`
- `docker compose config --quiet` i `docker compose ps -a`, jeśli istnieje `docker-compose.yml`

Jeśli kontenery działają, uruchom też `py -3 scripts/testy.py --integracja`. Jeśli nie, napisz, że testy integracyjne pominięto. Kontenerów nie uruchamiaj tylko na potrzeby tego sprawdzenia.

Podaj: co jest gotowe, co nie przechodzi i dlaczego, jaki jest następny krok. Niczego nie poprawiaj bez prośby. Niespełnione wymaganie przyszłego zadania to nie błąd.
