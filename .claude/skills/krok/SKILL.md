---
name: krok
description: Realizuje jeden krok zadania według zatwierdzonego planu, od wymagań przez kod i testy do podsumowania dla użytkownika. Używaj, gdy użytkownik prosi o napisanie lub dokończenie kroku.
argument-hint: "[zadanie] [krok]"
arguments: [zad, krok]
---

Zrealizuj krok $krok zadania $zad.

1. **Przygotowanie.** Przeczytaj `docs/plany/zad$zad.md`. Bez zatwierdzonego planu zacznij od `/plan-zadania $zad`. Pracuj na branchu z planu. Jeśli go nie ma, utwórz go z `main`.
2. **Wymagania.** Przeczytaj punkty zadania i pułapki w `docs/WYMAGANIA.md`. Jeśli podejście różni się od planu, opisz różnicę i poczekaj na zgodę.
3. **Kod i testy.** Pisz w głównej sesji albo uruchom agentów, jeśli tak mówi plan. Równoległych implementatorów uruchom w jednej wiadomości. Gdy skończą, obejrzyj ich pliki, skopiuj je z worktree do głównego katalogu i uruchom testy ponownie. Potem posprzątaj: `git worktree list` i `git worktree remove --force <ścieżka>` dla worktree, z których pliki są już skopiowane.
4. **Sprawdzenie.**
   - `py -3 scripts/testy.py` i `py -3 scripts/testy.py --lint`
   - gdy krok zmienia kontenery lub przepływ danych: `/uruchom-platforme` i `py -3 scripts/testy.py --integracja --zad $zad`
   - gdy krok ma nieoczywistą logikę: zepsuj ją celowo w kopii poza repo, w kilku miejscach, i sprawdź, czy testy to wykrywają. Lukę uzupełnij testem.
5. **Recenzja,** jeśli plan ją przewiduje. Potwierdzone błędy popraw i powtórz testy.
6. **Wymagania i dokumentacja.** Oznacz `[x]` przy punktach, których działanie potwierdzono. Zaktualizuj `README.md`, jeśli zmienił się sposób uruchomienia.
7. **Oddanie.** Napisz raport według sekcji „Raport po wykonaniu planu” w `CLAUDE.md`. Dodaj 2-4 pojęcia, które ten krok ilustruje (np. replikacja logiczna, offset, checkpoint), z odniesieniem do kodu, bo użytkownik musi umieć obronić projekt. Zakończ pytaniem o akceptację i commit z podaną nazwą. Bez niej nie commituj i nie odhaczaj kroku w `docs/PLAN.md`.
