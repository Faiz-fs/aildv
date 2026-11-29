"""Local environment discovery regression checks (v0.2.0, M4)."""

import json

from aildv import environment
from aildv.cli import main
from aildv.component_classifier import classify_components
from aildv.environment import discover_environment
from aildv.inspector import inspect_repository
from aildv.project_reader import read_projects


def put(root, relative, content=""):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def build(root):
    info = inspect_repository(root)
    projects = read_projects(root)
    return info, projects, classify_components(info, projects)


def test_env_var_names_only_values_never_read(tmp_path):
    put(tmp_path, "docker-compose.yml",
        "services:\n"
        "  db:\n"
        "    image: postgres:15\n"
        "    environment:\n"
        "      DB_PASSWORD: s3cr3t-value\n"
        "  api:\n"
        "    environment:\n"
        "      - API_KEY=abc123\n")
    put(tmp_path, ".gitlab-ci.yml", "variables:\n  DEPLOY_TOKEN: tok-value\n")
    info, projects, _ = build(tmp_path)
    report = discover_environment(tmp_path, info, projects)

    assert "DB_PASSWORD" in report["env_var_names"]
    assert "API_KEY" in report["env_var_names"]
    assert "DEPLOY_TOKEN" in report["env_var_names"]
    serialized = json.dumps(report)
    assert "s3cr3t-value" not in serialized
    assert "abc123" not in serialized
    assert "tok-value" not in serialized


def test_compose_services_detected(tmp_path):
    put(tmp_path, "docker-compose.yml",
        "services:\n  db:\n    image: postgres:15\n  cache:\n    image: redis:7\n")
    info, projects, _ = build(tmp_path)
    report = discover_environment(tmp_path, info, projects)
    assert report["docker"]["services"] == ["cache", "db"]
    assert report["docker"]["compose_files"] == ["docker-compose.yml"]


def test_missing_pytest_is_blocked_not_failed(tmp_path, monkeypatch):
    put(tmp_path, "pytest.ini", "[pytest]\n")
    monkeypatch.setattr(environment, "_pytest_available", lambda python, cwd: (False, "missing"))
    info, projects, _ = build(tmp_path)
    report = discover_environment(tmp_path, info, projects)
    assert any("pytest" in name for name in report["blocked"])
    assert report["setup_recommendations"]
    # Blocked is never reported as a failure.
    assert all("fail" not in item.lower() or "blocked" in item.lower() for item in report["blocked"])


def test_docker_missing_blocks_compose(tmp_path, monkeypatch):
    put(tmp_path, "docker-compose.yml", "services:\n  db:\n    image: postgres:15\n")
    monkeypatch.setattr(environment.shutil, "which", lambda cmd: None)
    info, projects, _ = build(tmp_path)
    report = discover_environment(tmp_path, info, projects)
    assert report["docker"]["available"] is False
    assert any("docker" in item.lower() for item in report["blocked"])


def test_interpreter_prefers_local_venv(tmp_path, monkeypatch):
    monkeypatch.delenv("AILDV_PYTHON", raising=False)
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    executable = "Scripts/python.exe" if environment.sys.platform == "win32" else "bin/python"
    local = tmp_path / ".venv" / executable
    local.parent.mkdir(parents=True)
    local.touch()
    put(tmp_path, "go.mod", "module example\n")
    info, projects, _ = build(tmp_path)
    report = discover_environment(tmp_path, info, projects)
    assert report["interpreter"]["source"] == "local virtual environment"
    assert report["interpreter"]["path"] == str(local)


def test_cli_env_json(tmp_path, capsys):
    put(tmp_path, "go.mod", "module example\n")
    assert main(["env", str(tmp_path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert "interpreter" in payload
    assert "blocked" in payload
    assert "env_var_names" in payload


def test_cli_env_text(tmp_path, capsys):
    put(tmp_path, "go.mod", "module example\n")
    assert main(["env", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "Interpreter" in out
    assert "Test frameworks" in out