"""Testy, lint i stan wymagań projektu.

    py -3 scripts/testy.py                testy jednostkowe, grupy równolegle, bez Dockera
    py -3 scripts/testy.py --zad 4        testy jednostkowe jednego zadania
    py -3 scripts/testy.py --integracja   testy wymagające działających kontenerów (także z --zad)
    py -3 scripts/testy.py --lint         Ruff i poprawność docker-compose.yml
    py -3 scripts/testy.py --stan         spełnione wymagania według docs/WYMAGANIA.md i statusy planów

W worktree skrypt używa .venv głównego katalogu, ale testuje kod z worktree.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASKS = range(1, 7)
NO_TESTS_COLLECTED = 5  # kod wyjścia pytest, gdy nie wybrano żadnego testu


def find_python() -> str:
    """Interpreter z .venv tego katalogu albo, w worktree, głównego; inaczej bieżący."""
    git_dir = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                             cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout.strip()
    for directory in [ROOT, *([Path(git_dir).parent] if git_dir else [])]:
        for relative in ("Scripts/python.exe", "bin/python"):
            if (directory / ".venv" / relative).is_file():
                return str(directory / ".venv" / relative)
    return sys.executable


def run_tests(interpreter: str, target: Path, integration: bool) -> tuple[str, int, str]:
    # PYTHONUTF8=0: na Windowsie test wykryje plik otwarty bez encoding="utf-8".
    env = {**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "utf-8"}
    marker = "integration" if integration else "not integration"
    # Testy integracyjne potrzebują haseł i portów z .env, a uv przekazuje je bez wypisywania.
    launcher = ["uv", "run", "--no-sync", "--env-file", ".env", "python"] if integration else [interpreter]
    p = subprocess.run([*launcher, "-m", "pytest", "-q", "--no-header", "--color=no", "--tb=short",
                        "-p", "no:cacheprovider", "-m", marker, str(target)],
                       cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    name = target.relative_to(ROOT / "tests").with_suffix("").as_posix()
    return name, p.returncode, (p.stdout + p.stderr).strip()


def lint(interpreter: str) -> int:
    ruff = subprocess.run([interpreter, "-m", "ruff", "check", "."], cwd=ROOT).returncode
    if shutil.which("docker") is None:
        print("Kontrola docker-compose.yml pominięta: nie znaleziono docker w PATH.")
        return ruff
    # Z szablonem zamiast .env: działa w świeżym klonie i w CI, a przy okazji wykrywa zmienną spoza szablonu.
    compose = subprocess.run(["docker", "compose", "--env-file", ".env.example", "config", "--quiet"], cwd=ROOT).returncode
    print(f"docker-compose.yml: {'FAIL' if compose else 'PASS'}")
    return int(bool(ruff or compose))


def print_status() -> int:
    requirements = (ROOT / "docs/WYMAGANIA.md").read_text(encoding="utf-8")
    sections = re.split(r"^### Zadanie (\d): *", requirements, flags=re.M)
    for number, text in zip(sections[1::2], sections[2::2], strict=True):
        text = re.split(r"^## ", text, flags=re.M)[0]
        items = re.findall(r"^- \[([ x])\] (.+)$", text, flags=re.M)
        plan = ROOT / f"docs/plany/zad{number}.md"
        status = re.search(r"^Status: *(.+)$", plan.read_text(encoding="utf-8"), flags=re.M) if plan.is_file() else None
        print(f"Zadanie {number}, {text.splitlines()[0]}: {sum(mark == 'x' for mark, _ in items)}/{len(items)}"
              f" (plan: {status[1] if status else 'brak'})")
        for mark, description in items:
            print(f"  [{mark}] {description}")
    return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Testy, lint i stan wymagań projektu.")
    parser.add_argument("--zad", dest="task", type=int, choices=TASKS)
    parser.add_argument("--integracja", dest="integration", action="store_true")
    parser.add_argument("--lint", action="store_true")
    parser.add_argument("--stan", dest="status", action="store_true")
    args = parser.parse_args()
    if args.status:
        return print_status()
    interpreter = find_python()
    if args.lint:
        return lint(interpreter)

    if args.task:
        targets = [d for d in [ROOT / f"tests/zad{args.task}"] if d.is_dir()]
    else:
        targets = sorted([*(ROOT / "tests").glob("zad[1-6]"), *(ROOT / "tests").glob("test_*.py")])
    if args.integration and not (ROOT / ".env").is_file():
        print("Testy integracyjne wymagają pliku .env. Utwórz go: cp .env.example .env")
        return 1
    if args.integration:
        # Osobne pliki mogą działać jednocześnie, bo testy nie zmieniają danych ani kontenerów platformy.
        targets = sorted(file for t in targets for file in (t.glob("test_*.py") if t.is_dir() else [t]))
    # Testy integracyjne głównie czekają na usługi, a jednostkowe obciążają procesor lokalnym Sparkiem.
    with ThreadPoolExecutor(max_workers=6 if args.integration else 3) as pool:
        results = [r for r in pool.map(lambda t: run_tests(interpreter, t, args.integration), targets)
                   if r[1] != NO_TESTS_COLLECTED]
    if not results:
        print("Brak testów w tym zakresie, więc nic nie uruchomiono.")
        return 0
    for name, code, output in results:
        print(f"=== {name}: {'PASS' if code == 0 else 'FAIL'} ===")
        # Spark dopisuje swoje komunikaty po podsumowaniu pytest.
        summaries = [line for line in output.splitlines() if re.search(r"\d+ passed", line)]
        print(output if code or not summaries else summaries[-1])
    return int(any(code for _, code, _ in results))


if __name__ == "__main__":
    sys.exit(main())
