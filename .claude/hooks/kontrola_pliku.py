"""Hook PostToolUse: sprawdza edytowany plik i przekazuje Claude znalezione problemy.

*.py: Ruff. connect/*.json: poprawność JSON, w tym brak komentarzy.
docker-compose*.yml: docker compose config, które nie wymaga działającego Dockera.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run_command(*command: str) -> str | None:
    """Treść błędu albo None, gdy polecenie się powiodło."""
    p = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=50)
    return None if p.returncode == 0 else (p.stdout + p.stderr).strip()


def check_file(file_path: Path) -> str | None:
    if file_path.suffix == ".py":
        ruff = next((r for r in (ROOT / ".venv/Scripts/ruff.exe", ROOT / ".venv/bin/ruff") if r.is_file()), None)
        if ruff is None:
            return "Lint pominięty: brak Ruffa w .venv. Uruchom uv sync --locked."
        return run_command(str(ruff), "check", "--quiet", "--output-format=concise", str(file_path))
    if file_path.suffix == ".json" and file_path.parent.name == "connect":
        try:
            json.loads(file_path.read_text(encoding="utf-8"))
        except ValueError as e:
            return f"Niepoprawny JSON: {e}"
    if file_path.name.startswith("docker-compose") and file_path.suffix in {".yml", ".yaml"}:
        if shutil.which("docker") is None:
            return "Kontrola pominięta: nie znaleziono docker w PATH."
        # Szablon zamiast .env: nie wymaga pliku użytkownika i wykrywa zmienną, której w szablonie brakuje.
        return run_command("docker", "compose", "--env-file", ".env.example", "-f", str(file_path), "config", "--quiet")
    return None


def main() -> None:
    payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    file_path = Path(payload.get("tool_input", {}).get("file_path", "")).resolve()
    if not file_path.is_file() or not file_path.is_relative_to(ROOT) or ".venv" in file_path.parts:
        return
    if problem := check_file(file_path):
        message = f"Kontrola pliku {file_path.name}:\n{problem}"
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": message}}))


if __name__ == "__main__":
    main()
