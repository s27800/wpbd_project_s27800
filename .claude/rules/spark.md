---
paths:
  - "spark/**"
  - "tests/zad4/**"
  - "tests/zad5/**"
---

# Spark i Delta

- Kod działa w kontenerze na Pythonie 3.10, więc nie używaj składni z 3.11+.
- Wiadomość AVRO ze Schema Registry zaczyna się od 5 bajtów (bajt zerowy i id schematu). Odetnij je przed `from_avro`, a schemat pobierz z rejestru.
- Zdarzenie Debezium ma pola `before`, `after`, `op` (`c`, `u`, `d`, `r`) i `ts_ms`. Przy usunięciu `after` jest puste.
- Każde zapytanie strumieniowe ma własny checkpoint w MinIO. Zmiana schematu lub trybu zapisu wymaga nowego checkpointu.
- Spark może powtórzyć mikropartię. Zapis w `foreachBatch` musi dać ten sam wynik po ponowieniu: `MERGE` po kluczu, najpierw z wyborem najnowszego zdarzenia dla klucza.
- Jary instaluj przy budowie obrazu, a nie przez `--packages` przy każdym starcie.
- Transformacje pisz jako funkcje `DataFrame -> DataFrame` i testuj na fixture `spark` z `tests/conftest.py`. Zapis plików i Deltę testuj w kontenerze: lokalny Spark na Windowsie nie ma `winutils`.
- Zamiast UDF-ów używaj funkcji wbudowanych.
