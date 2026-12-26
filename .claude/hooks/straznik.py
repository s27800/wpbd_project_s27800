"""Hook PreToolUse: chroni sekrety i gałąź main, pyta przed usunięciem danych z Dockera.

Czyta opis wywołania narzędzia (JSON) ze stdin. Brak wypisanej decyzji oznacza, że działają
zwykłe reguły uprawnień. Awaria skryptu blokuje wywołanie ("onFailure": "block" w settings.json).
To ochrona przed pomyłką, a nie granica bezpieczeństwa: polecenie da się zapisać tak, że jej uniknie.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys

# Ścieżki względem katalogu repo (po odcięciu .claude/worktrees/<nazwa>/).
SECRET = re.compile(r"(^|/)\.env(\.(?!example$)[\w.-]+)?$", re.IGNORECASE)
COMMIT_HEADER = re.compile(r"^(feat|fix|test|docs|refactor|chore|ci)(\((zad[1-6]|claude|repo)\))?: \S.*$")

DELETE_PROGRAMS = {"rm", "del", "rmdir", "remove-item"}
WRAPPERS = {"time", "timeout", "env", "nohup", "nice", "command", "sudo"}
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree"}

# Tekst wieloliniowy to dane, a nie polecenia: heredoc, "$(cat <<EOF ...)" i here-string PowerShella.
QUOTED_HEREDOC = re.compile(r"\"\$\(cat <<-?[ \t]*(['\"]?)(\w+)\1\n(.*?)\n[ \t]*\2\s*\)\"", re.DOTALL)
HEREDOC = re.compile(r"((?<!<)<<-?[ \t]*(['\"]?)(\w+)\2[^\n]*)\n(?:.*?\n)?[ \t]*\3(?=\n|$)", re.DOTALL)
HERE_STRING = re.compile(r"@(['\"])\n(.*?)\n\1@", re.DOTALL)


def decide(kind: str, reason: str) -> None:
    result = {"hookEventName": "PreToolUse", "permissionDecision": kind, "permissionDecisionReason": reason}
    print(json.dumps({"hookSpecificOutput": result}))
    sys.exit(0)


def relative_path(path: str, cwd: str, project: str) -> str | None:
    """Ścieżka względem repo (lub worktree); None, gdy plik leży poza projektem."""
    # Git Bash zapisuje D:\x jako /d/x
    path = re.sub(r"^/([a-zA-Z])/", r"\1:/", path) if os.name == "nt" else path
    absolute = os.path.normpath(os.path.join(cwd, path))
    try:
        rel = os.path.relpath(absolute, project).replace("\\", "/")
    except ValueError:  # inny dysk
        return None
    if rel.startswith("../"):
        return None
    return re.sub(r"^\.claude/worktrees/[^/]+/?", "", rel) or "."


def check_deletion(args: list[str], cwd: str, project: str) -> None:
    if any(relative_path(a, cwd, project) in {".", "*"} for a in args if not a.startswith("-")):
        decide("deny", "To polecenie usuwa cały projekt.")


def split_segments(command: str, powershell: bool) -> list[list[str]]:
    """Dzieli polecenie na proste części; tekst w cudzysłowie zostaje jednym słowem."""
    command = command.replace("\r\n", "\n")
    if powershell:
        command = HERE_STRING.sub(lambda m: "'" + m[2].replace("'", "") + "'", command)
    else:
        command = QUOTED_HEREDOC.sub(lambda m: "'" + m[3].replace("'", "") + "'", command)
        command = HEREDOC.sub(r"\1", command)
    lex = shlex.shlex(command, posix=True, punctuation_chars=";&|()<>\n")
    lex.whitespace, lex.commenters, lex.whitespace_split = " \t\r", "", True
    if powershell:
        lex.escape = ""
    result: list[list[str]] = [[]]
    try:
        for word in lex:
            if word and set(word) <= set(";&|()\n"):
                result.append([])
            else:
                result[-1].append(word)
    except ValueError:  # niesparowany cudzysłów
        result = [re.split(r"\s+", w.strip()) for w in re.split(r"[;&|\n]+", command) if w.strip()]
    return [s for s in result if s]


def strip_wrappers(words: list[str]) -> list[str]:
    """Usuwa z początku ZMIENNA=wartość oraz programy takie jak time czy timeout 60."""
    while words:
        if re.match(r"^\w+=", words[0]):
            words = words[1:]
        elif words[0] in WRAPPERS:
            words = words[1:]
            while words and re.match(r"^(-|\d+[smh]?$)", words[0]):
                words = words[1:]
        else:
            break
    return words


def strip_search_pattern(program: str, args: list[str]) -> list[str]:
    """Argumenty bez wzorca wyszukiwania: w grep '\\.env' README.md nazwa .env to tylko tekst.

    Pomija najwyżej jeden argument, a gdy nie wiadomo, który jest wzorcem, nie pomija żadnego.
    """
    if program in {"select-string", "sls"}:
        for i, a in enumerate(args):
            if a.lower() == "-pattern":
                return args[:i + 1] + args[i + 2:]
        return args[1:] if args and not args[0].startswith("-") else args
    if program not in {"grep", "egrep", "fgrep", "rg"}:
        return args
    # Te opcje przyjmują nazwę pliku lub glob, więc pierwszy zwykły argument może nie być wzorcem.
    if any(re.match(r"^(-\w*[fg]|--(file|files|include|glob|iglob|ignore-file|pre)\b)", a) for a in args):
        return args
    for i, a in enumerate(args):
        if re.match(r"^(-\w*e|--regexp)$", a):
            return args[:i + 1] + args[i + 2:]
    if any(re.match(r"^(-\w*e|--regexp=)", a) for a in args):  # wzorzec przyklejony do opcji
        return args
    for i, a in enumerate(args):
        if not a.startswith("-"):
            return args[:i] + args[i + 1:]
    return args


def git(cwd: str, *args: str) -> str | None:
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=5)
    return p.stdout.strip() if p.returncode == 0 else None


def commit_header(args: list[str]) -> str | None:
    """Pierwszy wiersz wiadomości z -m, -am, -m"x" lub --message=x; None, gdy wiadomość jest podana inaczej."""
    for i, a in enumerate(args):
        m = re.match(r"^(?:--message(?:=|$)|-[a-zA-Z]*?m)(.*)$", a, re.DOTALL)
        if m:
            text = m[1] or (args[i + 1] if i + 1 < len(args) else "")
            return (text.splitlines() or [""])[0]
    return None


def switched_branch(subcommand: str, args: list[str]) -> str | None:
    """Gałąź, na którą przechodzi git switch / git checkout."""
    for i, a in enumerate(args[:-1]):
        if a in {"-c", "-C", "-b", "-B", "--create"}:
            return args[i + 1]
    names = [a for a in args if not a.startswith("-")]
    if names and (subcommand == "switch" or names == ["main"]):
        return names[0]
    return None


def check_git(words: list[str], cwd: str, project: str, branch: str | None) -> str | None:
    """Zwraca gałąź, na której będą działać dalsze części polecenia (None: bieżąca)."""
    i = 1
    while i < len(words) and words[i].startswith("-"):
        if words[i] == "-C" and i + 1 < len(words):
            cwd = os.path.join(cwd, words[i + 1])
        i += 2 if words[i] in GIT_OPTIONS_WITH_VALUE else 1
    if i >= len(words):
        return branch
    subcommand, args = words[i], words[i + 1:]

    if subcommand in {"switch", "checkout"}:
        return switched_branch(subcommand, args) or branch
    if subcommand == "rm":
        check_deletion(args, cwd, project)
    if subcommand == "add" and any(re.match(r"^(--force|-\w*f\w*)$", a) for a in args):
        decide("deny", "git add --force omija .gitignore, w tym ochronę .env.")
    if subcommand not in {"commit", "push", "merge", "cherry-pick", "revert"}:
        return branch

    if "--no-verify" in args or (subcommand == "commit" and any(re.match(r"^-[a-ln-zA-Z]*n", a) for a in args)):
        decide("deny", "Nie omijaj hooków gita (--no-verify). Napraw przyczynę.")

    on_main = (branch or git(cwd, "branch", "--show-current")) == "main"
    if subcommand != "push" and on_main and git(cwd, "rev-parse", "--verify", "-q", "HEAD"):
        decide("deny", f"git {subcommand} na main jest zablokowany. Najpierw przejdź na branch "
                       "(git switch -c feat/zadN-nazwa). Do main zmiany trafiają przez PR, który scala użytkownik.")
    if subcommand == "push":
        targets = [a for a in args if not a.startswith("-")][1:]
        if (any(re.match(r"^(--force.*|--mirror|--delete|--prune|-(?!-)\w*[fd]\w*)$", a) for a in args)
                or any(c[0] in "+:" for c in targets if c)):
            decide("deny", "Wymuszony push i usuwanie zdalnych gałęzi wykonuje wyłącznie użytkownik.")
        targets_main = (any(re.search(r"(^|[:/])main$", c) for c in targets)
                        or (on_main and (not targets or "HEAD" in targets))
                        or any(a in {"--all", "--branches"} for a in args))
        # Pierwszy push main jest potrzebny, żeby na GitHubie było do czego otwierać PR-y.
        if targets_main and git(cwd, "rev-parse", "--verify", "-q", "origin/main"):
            decide("deny", "Push na main jest zablokowany. Wypchnij branch roboczy i otwórz PR.")
    if subcommand == "commit":
        header = commit_header(args)
        if header is not None and (len(header) > 72 or not COMMIT_HEADER.match(header)):
            decide("deny", f"Nagłówek commita niezgodny z konwencją: {header!r}. Wzór: "
                           "typ(zakres): opis po polsku, do 72 znaków. Typy: feat, fix, test, docs, refactor, "
                           "chore, ci. Zakresy: zad1-zad6, claude, repo.")
    return branch


def check_gh(words: list[str]) -> str | None:
    """Zwraca pytanie do użytkownika, gdy polecenie zmienia coś na GitHubie poza zwykłym PR-em."""
    args, i = [], 1
    while i < len(words):
        if words[i] in {"-R", "--repo"}:
            i += 2
            continue
        args.append(words[i])
        i += 1
    if args[:2] == ["pr", "merge"]:
        decide("deny", "PR-y scala wyłącznie użytkownik.")
    if args[:1] == ["api"]:
        method = re.search(r"(?:^| )(?:-X|--method)[ =]?(\w+)", " ".join(args))
        has_fields = any(re.match(r"^(-[fF]|--field|--raw-field|--input)", a) for a in args)
        if method[1].upper() != "GET" if method else has_fields:
            if any(re.search(r"/(pulls/\d+/merge|merges)$", a) for a in args):
                decide("deny", "PR-y scala wyłącznie użytkownik.")
            return "To polecenie zmienia dane na GitHubie przez API. Uruchomić?"
    if args[:1] == ["repo"] and args[1:2] and args[1] in {"delete", "edit", "rename", "archive", "create"}:
        return f"gh repo {args[1]} zmienia ustawienia repozytorium na GitHubie. Uruchomić?"
    return None


def check_docker(words: list[str]) -> str | None:
    """Zwraca pytanie do użytkownika, gdy polecenie bezpowrotnie usuwa dane."""
    args = words[1:]
    with_volumes = any(re.match(r"^(--volumes|-(?!-)\w*v\w*)$", a) for a in args)
    if "down" in args and with_volumes:
        return "docker compose down -v usuwa wolumeny: bazę, tematy Kafki, checkpointy i dane w MinIO. Uruchomić?"
    if args[:1] in (["volume"], ["system"]) and {"rm", "remove", "prune"} & set(args[1:]):
        return f"docker {args[0]} usuwa dane, być może także innych projektów. Uruchomić?"
    return None


def check_command(command: str, powershell: bool, cwd: str, project: str) -> str | None:
    """Kończy z decyzją "deny" albo zwraca pytanie, które trzeba zadać użytkownikowi."""
    question = branch = None
    for words in map(strip_wrappers, split_segments(command, powershell)):
        if not words:
            continue
        program = re.sub(r"\.exe$", "", words[0].replace("\\", "/").rsplit("/", 1)[-1].lower())
        if program == "cd" and len(words) == 2:
            cwd = os.path.join(cwd, re.sub(r"^/([a-zA-Z])/", r"\1:/", words[1]))
            continue
        if program == "git":
            branch = check_git(words, cwd, project, branch)
            continue
        if program == "gh":
            question = check_gh(words) or question
            continue
        if program in {"bash", "sh"} and "-c" in words[:-1]:
            question = check_command(words[words.index("-c") + 1], False, cwd, project) or question
            continue
        if program in {"docker", "docker-compose"}:
            question = check_docker(words) or question
        if program in {"docker", "docker-compose", "uv"}:  # wczytują .env, nie pokazując go
            words = [s for i, s in enumerate(words) if i == 0 or words[i - 1] != "--env-file"]

        if any(SECRET.search(s.replace("\\", "/")) for s in strip_search_pattern(program, words[1:])):
            decide("deny", "Plik .env zawiera hasła. Czyta go i zmienia tylko użytkownik.")

        if program in DELETE_PROGRAMS:
            check_deletion(words[1:], cwd, project)
    return question


def main() -> None:
    payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    tool_input = payload.get("tool_input", {})
    cwd = payload.get("cwd") or os.getcwd()
    project = os.environ.get("CLAUDE_PROJECT_DIR") or cwd
    tool = payload.get("tool_name", "")

    if tool in {"Bash", "PowerShell", "Monitor"}:
        question = check_command(tool_input.get("command", ""), tool == "PowerShell", cwd, project)
        if question:
            decide("ask", question)
        return

    rel = relative_path(tool_input.get("file_path") or tool_input.get("notebook_path") or "", cwd, project)
    if rel is None:
        return
    if SECRET.search(rel):
        decide("deny", "Plik .env zawiera hasła. Czyta go i zmienia tylko użytkownik.")


if __name__ == "__main__":
    main()
