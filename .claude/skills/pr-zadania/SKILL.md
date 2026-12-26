---
name: pr-zadania
description: Przygotowuje pull request ukończonego zadania lub innej zmiany, także jako draft, czyli końcową weryfikację, recenzję, opis po polsku, push i utworzenie PR-a za zgodą. Używaj, gdy zadanie jest gotowe lub użytkownik prosi o PR.
argument-hint: "[numer zadania lub nazwa zmiany] [draft]"
---

Przygotuj PR dla: $ARGUMENTS.

1. Wykonaj `/sprawdz`. Dla zadania wszystkie jego punkty w `docs/WYMAGANIA.md` muszą być spełnione; draft może powstać wcześniej, z wypisanymi brakami. Niezacommitowane zmiany wyjaśnij z użytkownikiem.
2. Dla zadania uruchom recenzenta na `git diff main...HEAD`, chyba że zrobił to już na tej samej wersji kodu. Każdy zgłoszony błąd najpierw odtwórz, a potwierdzone popraw z testem i powtórz testy. Poprawki wymagają zgody na commit: pokaż je razem z opisem PR-a i zapytaj raz o commit, push i PR.
3. Napisz opis według `.github/pull_request_template.md`. Czytelnik nie zna tej rozmowy: wyjaśnij cel i decyzje, a nie przebieg prac. Zaznacz tylko to, co faktycznie uruchomiono, i podaj wyniki. Nie wklejaj zawartości `.env`.
4. Tytuł ma format commita, np. `feat(zad1): symuluj sprzedaż części`.
5. Pokaż tytuł i opis. Bezpośrednia prośba o PR jest zgodą na push brancha i utworzenie PR-a, jeśli po niej nie powstały poprawki; w innym przypadku na nią poczekaj. Następnie wykonaj `git push -u origin <branch>`, zapisz opis w pliku tymczasowym poza repo i uruchom `gh pr create --base main --title "..." --body-file <plik>`. Gdy użytkownik chce wersję roboczą, dodaj `--draft`.
6. Po utworzeniu sprawdź CI przez `gh pr checks`. PR scala użytkownik.

Jeśli na GitHubie nie ma jeszcze brancha `main`, najpierw zapytaj o zgodę na jego wypchnięcie.
