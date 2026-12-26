---
name: plan-zadania
description: Przygotowuje plan zadania projektu, w tym podział na kroki oraz to, jakich agentów, kiedy i jak uruchomić. Używaj na początku każdego zadania, przed napisaniem kodu, oraz gdy plan trzeba zmienić.
argument-hint: "[numer zadania 1-6]"
---

Przygotuj plan dla zadania $ARGUMENTS. Na tym etapie nie pisz kodu.

1. Uruchom `py -3 scripts/testy.py --stan`. Przez `gh pr list --state all` i `git fetch` sprawdź, czy PR poprzedniego zadania jest scalony, a `main` aktualny. Jeśli wcześniejsze zadania nie są gotowe, powiedz o tym i zapytaj, co robić.
2. Przeczytaj `docs/WYMAGANIA.md`: punkty zadania, decyzje i pułapki. Zajrzyj do części `docs/NOTATKI_TECHNICZNE.md` dotyczącej tego zadania. Części nieoznaczone jako sprawdzone nie były uruchamiane, więc zaplanuj ich sprawdzenie.
3. Podziel zadanie na kroki. Krok to jedna działająca, sprawdzalna całość i jeden commit. Każdy punkt wymagań musi mieć krok, który go spełnia, i sposób sprawdzenia. Porównaj podział z `docs/PLAN.md` i zachowaj jego numerację, a różnice wskaż użytkownikowi.
   Liczby, od których zależy działanie (proporcje, tempo, limity pamięci i czasu), sprawdź rachunkiem lub krótką próbą, zanim trafią do planu.
4. Dobierz agentów. Domyślnie krok powstaje w głównej sesji. Agent musi mieć konkretny powód:
   - `implementator`: co najmniej dwa kroki są od siebie niezależne, zmieniają różne pliki i są na tyle duże, że równoległa praca się opłaca. Kroki, na których się opierają, muszą być już zacommitowane, bo worktree powstaje z `HEAD`.
   - `recenzent`: krok ma nieoczywistą logikę albo błąd przeniósłby się na kolejne zadania. Zawsze raz przed PR-em.
   - `diagnosta`: tylko warunkowo, po dwóch nieudanych próbach naprawy.
   Niezależnych agentów uruchamiaj w tle jednocześnie, najwyżej trzech naraz.
5. Zapisz plan w `docs/plany/zadN.md` według [szablonu](szablon.md).
6. Pokaż użytkownikowi skrót: kroki, agentów i pytania wymagające decyzji. Poczekaj na zatwierdzenie. Potem ustaw w pliku status „zatwierdzony” z datą i dostosuj kroki w `docs/PLAN.md`.
7. Po zatwierdzeniu utwórz branch z planu od aktualnego `main` i zaproponuj commit planu, np. `docs(zad1): zaplanuj symulator sprzedaży`.

Gdy w trakcie prac plan przestaje pasować, zaktualizuj go i poproś o ponowną zgodę na zmienioną część.
