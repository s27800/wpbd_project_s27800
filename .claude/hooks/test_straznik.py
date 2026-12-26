"""Testy strażnika: uv run pytest .claude/hooks

Każdy przypadek uruchamia hook tak jak Claude Code: JSON na stdin, decyzja na stdout.
"-" oznacza brak decyzji, czyli zwykłe reguły uprawnień.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).with_name("straznik.py")
VALID_COMMIT = 'git commit -m "feat(zad1): wczytaj pliki CSV"'
STEP_FILE = "simulator/load_csv.py"


@pytest.fixture(scope="session")
def repo(tmp_path_factory):
    """Tymczasowe repozytoria w stanach, od których zależą decyzje o gicie."""
    def create(name: str, commit: bool = True, origin: bool = True, branch: str | None = None) -> Path:
        directory = tmp_path_factory.mktemp(name)

        def git(*args: str) -> None:
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                           cwd=directory, check=True, capture_output=True)
        git("init", "-b", "main")
        if commit:
            git("commit", "--allow-empty", "-m", "x")
            if origin:
                git("update-ref", "refs/remotes/origin/main", "HEAD")
        if branch:
            git("switch", "-c", branch)
        return directory
    return {
        "feat": create("feat", branch="feat/zad1-x"),
        "main": create("main"),
        "main_no_origin": create("main_no_origin", origin=False),
        "empty": create("empty", commit=False),
    }


def get_decision(tool: str, tool_input: dict, directory: Path) -> str:
    p = subprocess.run(
        [sys.executable, str(HOOK)], capture_output=True, check=True,
        input=json.dumps({"tool_name": tool, "tool_input": tool_input, "cwd": str(directory)}).encode(),
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(directory)},
    )
    return json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"] if p.stdout.strip() else "-"


@pytest.mark.parametrize(("state", "command", "expected"), [
    # commit
    ("feat", VALID_COMMIT, "-"),
    ("main", VALID_COMMIT, "deny"),
    ("empty", VALID_COMMIT, "-"),
    ("main", f"git add a && {VALID_COMMIT}", "deny"),
    ("feat", f"git switch main && {VALID_COMMIT}", "deny"),
    ("main", f"git switch -c feat/x && {VALID_COMMIT}", "-"),
    ("feat", 'git commit -m "fix(claude): popraw obsługę .env; docs/ i main" -m "treść (nawias) & inne > x"', "-"),
    ("feat", 'git commit -m "added stuff"', "deny"),
    ("feat", 'git commit -am "zle"', "deny"),
    ("feat", 'git commit -qm "zle"', "deny"),
    ("feat", 'git commit -m"zle"', "deny"),
    ("feat", 'git commit --message="zle"', "deny"),
    ("feat", 'git -C . commit -m "zle"', "deny"),
    ("feat", f'git commit -m "feat(zad1): {"x" * 80}"', "deny"),
    ("feat", "git commit -m \"$(cat <<'EOF'\nfeat(zad1): dodaj it's\n\ntreść\nEOF\n)\"", "-"),
    ("feat", "git commit -m \"$(cat <<'EOF'\nzle\nEOF\n)\"", "deny"),
    ("feat", f"{VALID_COMMIT} --no-verify", "deny"),
    ("feat", f"{VALID_COMMIT} -n", "deny"),
    ("main", "git cherry-pick abc", "deny"),
    ("main", "git revert HEAD", "deny"),
    ("main", "git merge feat/x", "deny"),
    ("main", "git pull", "-"),
    ("feat", "git merge main", "-"),
    ("feat", "git status --short --branch", "-"),
    # push
    ("feat", "git push", "-"),
    ("feat", "git push -u origin feat/zad1-x", "-"),
    ("feat", "git push origin main", "deny"),
    ("feat", "git push origin HEAD:main", "deny"),
    ("feat", "git push origin refs/heads/main", "deny"),
    ("main", "git push", "deny"),
    ("main_no_origin", "git push -u origin main", "-"),
    ("feat", "git push --all origin", "deny"),
    ("feat", "git push --force-with-lease", "deny"),
    ("feat", "git push -uf origin feat/x", "deny"),
    ("feat", "git push origin :feat/x", "deny"),
    # add, rm, mv
    ("feat", "git add -f .env", "deny"),
    ("feat", "git add .env.example", "-"),
    ("feat", "git rm -r .", "deny"),
    ("feat", "git mv docs/a.md .", "-"),
    ("feat", f"git rm {STEP_FILE}", "-"),
    # gh
    ("feat", 'gh pr create --title "feat(zad1): x" --body-file /tmp/a.md', "-"),
    ("feat", "gh pr checks 1", "-"),
    ("feat", "gh pr merge 3", "deny"),
    ("feat", "gh -R a/b pr merge 1", "deny"),
    ("feat", "gh api -X PUT repos/a/b/pulls/1/merge", "deny"),
    ("feat", "gh api repos/a/b", "-"),
    ("feat", "gh api -X DELETE repos/a/b", "ask"),
    ("feat", "gh repo edit --visibility private", "ask"),
    ("feat", "gh repo view", "-"),
])
def test_git_and_github(repo, state, command, expected):
    assert get_decision("Bash", {"command": command}, repo[state]) == expected


@pytest.mark.parametrize(("command", "expected"), [
    # sekrety
    ("cat .env", "deny"),
    ("cat < .env", "deny"),
    ("source .env", "deny"),
    ("cat .env.example", "-"),
    ("cp .env.example .env", "deny"),
    ("grep -r environ spark", "-"),
    # wzorzec wyszukiwania to tekst, ale przeszukiwany plik już nie
    (r"grep -niE 'klucz|\.env' README.md", "-"),
    (r"curl -s https://example.com | grep -n '\.env'", "-"),
    (r"grep -rn -e '\.env' docs", "-"),
    (r"rg '\.env' docs", "-"),
    ("grep KEY .env", "deny"),
    (r"grep '\.env' .env", "deny"),
    ("grep -e KEY .env", "deny"),
    ("grep -eKEY .env", "deny"),
    ("grep -A 3 KEY .env", "deny"),
    ("grep KEY < .env", "deny"),
    ("grep -f .env README.md", "deny"),
    ("grep -r --include .env KEY .", "deny"),
    ("rg -g .env KEY", "deny"),
    (r"grep '\.env' README.md && cat .env", "deny"),
    (r"grep '\.env' README.md > .env", "deny"),
    ("docker compose --env-file .env up -d", "-"),
    ("uv run --env-file .env pytest", "-"),
    ("docker compose --env-file .env up && cat .env", "deny"),
    # usunięcie całego projektu
    ("rm -rf .", "deny"),
    ("rm -rf *", "deny"),
    ("cd docs && rm -rf ..", "deny"),
    ("bash -c 'rm -rf .'", "deny"),
    ("rm docs/plany/zad1.md", "-"),
    ("rm -rf .venv", "-"),
    ("mv docs/a.md .", "-"),
    # tekst, a nie polecenia
    ("cat <<'EOF' > /tmp/x\nit's rm -rf .\ngit push origin main\nEOF", "-"),
    ("cat <<EOF > .env\ntekst\nEOF", "deny"),
    ("cat <<EOF > /tmp/x\ntekst\nEOF\nrm -rf .", "deny"),
    ("echo \"it's\" && echo it's", "-"),
    # dane w Dockerze
    ("docker compose up -d --build", "-"),
    ("docker compose down", "-"),
    ("docker compose down -v", "ask"),
    ("docker compose down --volumes --remove-orphans", "ask"),
    ("docker compose -f docker-compose.yml down -v", "ask"),
    ("docker-compose down -v", "ask"),
    ("cd spark && docker compose down -v && docker compose up", "ask"),
    ("docker volume rm wpbd_pg_data", "ask"),
    ("docker volume ls", "-"),
    ("docker system prune -af", "ask"),
    ("docker run --rm -v ./spark:/app alpine ls", "-"),
    # zależności: pyta settings.json, nie hook
    ("uv add requests", "-"),
])
def test_commands(repo, command, expected):
    assert get_decision("Bash", {"command": command}, repo["feat"]) == expected


@pytest.mark.parametrize(("command", "expected"), [
    ("Remove-Item -Recurse .", "deny"),
    ("Remove-Item docs\\plany\\zad1.md", "-"),
    ("docker compose down -v", "ask"),
    ("Get-Content .env", "deny"),
    (r"Select-String '\.env' README.md", "-"),
    (r"Select-String -Path README.md -Pattern '\.env'", "-"),
    ("Select-String KEY .env", "deny"),
    ("Select-String -Path .env KEY", "deny"),
    ("Select-String -Path README.md, .env -Pattern KEY", "deny"),
    ("Set-Content -Path simulator\\load_csv.py -Value x", "-"),
    ("git push origin main", "deny"),
    ("$t = @'\nit's rm -rf .\n'@\nSet-Content C:\\tmp\\x $t", "-"),
])
@pytest.mark.skipif(os.name != "nt", reason="ścieżki Windows")
def test_powershell(repo, command, expected):
    assert get_decision("PowerShell", {"command": command}, repo["feat"]) == expected


@pytest.mark.parametrize(("path", "expected"), [
    (STEP_FILE, "-"),
    ("CLAUDE.md", "-"),
    ("docs/WYMAGANIA.md", "-"),
    ("docs/plany/zad1.md", "-"),
    ("pyproject.toml", "-"),
    (".env.example", "-"),
    (".env", "deny"),
    (".env.local", "deny"),
    ("spark/../.env", "deny"),
    (".claude/worktrees/ag-1/.env", "deny"),
    (".claude/worktrees/ag-1/simulator/load_csv.py", "-"),
    ("../inny/.env", "-"),
])
def test_file_edits(repo, path, expected):
    assert get_decision("Edit", {"file_path": str(repo["feat"] / path)}, repo["feat"]) == expected
