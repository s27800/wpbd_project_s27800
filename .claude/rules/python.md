---
paths:
  - "**/*.py"
---

# Kod Python

- Nazwy w kodzie są po angielsku, a komentarze, docstringi i komunikaty po polsku.
- Adresy, hasła, nazwy tematów i bucketów bierz ze zmiennych środowiskowych. Brak wymaganej zmiennej ma dać błąd z jej nazwą, a nie wartość domyślną.
- Każde otwarcie pliku ma `encoding="utf-8"`: domyślne kodowanie na Windowsie psuje polskie znaki.
- Wartości w SQL przekazuj parametrami. Nazwy tabel i kolumn pochodzące z CSV składaj przez `psycopg.sql.Identifier`.
- Kwoty to `Decimal` w Pythonie i `NUMERIC` w bazie, nigdy `float`. Czas zapisuj w UTC.
- Start usługi może wyprzedzić zależność. Ponawiaj połączenie z limitem prób zamiast stałego `sleep`.
- Nie połykaj wyjątków. Komunikaty po polsku, z nazwą pliku, tabeli lub usługi.
- API bibliotek sprawdzaj w wersji zainstalowanej w `.venv`, nie z pamięci.
- Funkcje bez połączeń z usługami trzymaj osobno, żeby dało się je testować bez Dockera.
- Pliki testów integracyjnych działają równolegle. Test zakłada własną bazę, temat lub bucket o losowej nazwie i sprząta po sobie, a dane platformy tylko czyta. Restarty usług sprawdzaj ręcznie, poza pytest.
- Komentarz pisz tylko tam, gdzie kod nie tłumaczy powodu.
