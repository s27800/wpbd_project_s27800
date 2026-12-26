---
name: commit-kroku
description: Przygotowuje i, po zgodzie użytkownika, tworzy commit zgodny z konwencją projektu. Używaj, gdy użytkownik zaakceptował krok lub prosi o commit.
---

1. Sprawdź `git status --short --branch` i `git diff`. Na `main` nie commitujemy: utwórz branch w osobnym wywołaniu.
2. Uruchom `py -3 scripts/testy.py` i `py -3 scripts/testy.py --lint`, jeśli kod zmienił się od ostatniego przebiegu. Przy błędach przerwij i pokaż je.
3. Jeden commit obejmuje jeden krok lub jedną logiczną zmianę. Niezwiązane zmiany zaproponuj jako osobny commit. Zaakceptowany krok odhacz w `docs/PLAN.md` w tym samym commicie.
4. Pokaż listę plików i pełną treść wiadomości. Bezpośrednia prośba użytkownika o commit jest zgodą na commity w tym zakresie; w innym przypadku na nią poczekaj. Następnie dodaj pliki po nazwie i zatwierdź:

   ```bash
   git commit -m "feat(zad1): utwórz tabele na podstawie plików CSV" -m "Dlaczego tak, jeśli nie wynika to z kodu." -m "<stopka Co-Authored-By>"
   ```

Nagłówek: `typ(zakres): opis`, tryb rozkazujący, po polsku, małą literą, bez kropki, do 72 znaków. Treść wyjaśnia powód, a nie listę zmian. Pomiń ją, gdy nagłówek wystarcza.

Nie używaj `--amend` na wypchniętym commicie. Push to osobna decyzja użytkownika.
