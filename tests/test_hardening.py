"""Hardening regression checks (v0.9.0).

Compatibility of the v0.1.0 command surface, no network access, no secrets in
the repository, local-only connection targets, and safe generated files.
"""

import json
import re
from pathlib import Path

import pytest

from aildv.cli import main
from aildv.onboarding import AGENT_FILES, OUTPUT_FILES

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "aildv"

_DISALLOWED_NETWORK = ("import requests", "import httpx", "import aiohttp",
                       "import urllib", "from urllib", "import http.client")

_SECRET_PATTERNS = (
    re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY"),
    re.compile(r"(?i)\b(password|secret|api[_-]?key|token)\s*[=:]\s*['\"][^'\"]{12,}['\"]"),
)

# Files that intentionally contain fake secrets to exercise redaction.
_SECRET_SCAN_EXEMPT = {"tests/test_redaction.py"}


def test_no_network_libraries_in_source():
    for path in sorted(SRC.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for marker in _DISALLOWED_NETWORK:
            assert marker not in text, f"{path.name} must not use {marker}"


def test_connections_are_local_only():
    for path in sorted(SRC.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        if "create_connection(" in text:
            # Any module that opens a socket must target the loopback address.
            assert "127.0.0.1" in text, f"{path.name}: socket without a local target"


def test_no_secrets_in_tracked_files():
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.parts or ".venv" in path.parts:
            continue
        relative = path.relative_to(ROOT).as_posix()
        if relative in _SECRET_SCAN_EXEMPT or relative.startswith("docs/"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        for pattern in _SECRET_PATTERNS:
            assert not pattern.search(text), f"possible secret in {relative}"


def test_v01_command_surface_still_works(tmp_path, capsys):
    (tmp_path / "go.mod").write_text("module example\n", encoding="utf-8")
    with pytest.raises(SystemExit) as version_exit:
        main(["--version"])
    assert version_exit.value.code == 0
    capsys.readouterr()  # discard the version banner before reading JSON
    assert main(["inspect", str(tmp_path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert "classification" in payload and "languages" in payload
    assert main(["init", str(tmp_path), "--dry-run"]) == 0
    capsys.readouterr()  # discard the dry-run listing before reading JSON
    assert main(["verify", str(tmp_path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["executed"] is False and "steps" in payload


def test_generated_paths_are_known_and_local(tmp_path):
    (tmp_path / "go.mod").write_text("module example\n", encoding="utf-8")
    before = {path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*") if path.is_file()}
    assert main(["init", str(tmp_path), "--agents", "claude"]) == 0
    after = {path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*") if path.is_file()}
    created = after - before
    allowed = set(OUTPUT_FILES) | set(AGENT_FILES.values())
    assert created <= allowed
    assert created  # init actually wrote the docs


def test_unknown_command_is_rejected():
    with pytest.raises(SystemExit):
        main(["definitely-not-a-command"])


def test_missing_repository_path_is_rejected():
    with pytest.raises(SystemExit):
        main(["inspect", "Z:\\does-not-exist-aildv"])


def test_bad_timeout_is_rejected(tmp_path):
    (tmp_path / "go.mod").write_text("module example\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        main(["verify", str(tmp_path), "--timeout", "0"])