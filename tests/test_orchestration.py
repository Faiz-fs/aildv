"""Local service orchestration regression checks (v0.3.0)."""

import json
import socket
from types import SimpleNamespace

from aildv import orchestration
from aildv.cli import main
from aildv.inspector import inspect_repository
from aildv.orchestration import discover_services, start_services


def put(root, relative, content=""):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _report(tmp_path, monkeypatch, compose):
    put(tmp_path, "docker-compose.yml", compose)
    monkeypatch.setattr(orchestration.shutil, "which", lambda cmd: "/fake/bin/" + cmd)
    return discover_services(tmp_path, inspect_repository(tmp_path))


COMPOSE = (
    "services:\n"
    "  db:\n"
    "    image: postgres:15\n"
    "    ports:\n"
    "      - '5432:5432'\n"
    "  api:\n"
    "    build: .\n"
    "    depends_on:\n"
    "      - db\n"
    "    ports:\n"
    "      - '8080:8000'\n"
)


def test_service_graph_and_ports(tmp_path, monkeypatch):
    report = _report(tmp_path, monkeypatch, COMPOSE)
    names = [service["name"] for service in report["services"]]
    assert names == ["api", "db"]
    assert report["graph"] == {"api": ["db"], "db": []}
    api = next(service for service in report["services"] if service["name"] == "api")
    assert api["ports"] == [{"host": 8080, "container": 8000}]
    assert api["endpoints"] == ["http://localhost:8080"]
    assert api["build"] is True


def test_already_running_is_not_started_again(tmp_path, monkeypatch):
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]
    try:
        compose = f"services:\n  db:\n    image: postgres:15\n    ports:\n      - '{port}:5432'\n"
        report = _report(tmp_path, monkeypatch, compose)
        assert report["already_running"] == ["db"]
        assert report["start_plan"] == []
    finally:
        listener.close()


def test_start_plan_targets_only_pending_services(tmp_path, monkeypatch):
    report = _report(tmp_path, monkeypatch, COMPOSE)
    assert len(report["start_plan"]) == 1
    argv = report["start_plan"][0]["argv"]
    assert argv[0] == "docker-compose"
    assert argv[-3:] == ["up", "-d", "api"] or argv[-4:] == ["up", "-d", "api", "db"]


def test_start_requires_explicit_approval(tmp_path, capsys):
    put(tmp_path, "docker-compose.yml", COMPOSE)
    assert main(["services", str(tmp_path), "--start"]) == 2
    assert "approve" in capsys.readouterr().out.lower()


def test_service_startup_failure_is_distinct(tmp_path, monkeypatch):
    report = _report(tmp_path, monkeypatch, COMPOSE)
    monkeypatch.setattr(
        orchestration.subprocess, "run",
        lambda argv, **kwargs: SimpleNamespace(returncode=1, stdout="", stderr="boom"),
    )
    results = start_services(report)
    assert results[0]["status"] == "service-startup-failed"
    assert results[0]["status"] != "failed"


def test_unhealthy_service_is_service_startup_failed(tmp_path, monkeypatch):
    report = _report(tmp_path, monkeypatch, COMPOSE)
    monkeypatch.setattr(
        orchestration.subprocess, "run",
        lambda argv, **kwargs: SimpleNamespace(returncode=0, stdout="", stderr=""),
    )
    monkeypatch.setattr(orchestration, "_wait_healthy", lambda service, timeout: False)
    results = start_services(report)
    assert results[0]["status"] == "service-startup-failed"
    assert "healthy" in results[0]["reason"]


def test_start_blocked_when_docker_missing(tmp_path, monkeypatch):
    put(tmp_path, "docker-compose.yml", COMPOSE)
    monkeypatch.setattr(orchestration.shutil, "which", lambda cmd: "/fake/bin/" + cmd)
    report = discover_services(tmp_path, inspect_repository(tmp_path))
    monkeypatch.setattr(orchestration.shutil, "which", lambda cmd: None)
    results = start_services(report)
    assert results[0]["status"] == "blocked"


def test_cli_services_json(tmp_path, monkeypatch, capsys):
    put(tmp_path, "docker-compose.yml", COMPOSE)
    monkeypatch.setattr(orchestration.shutil, "which", lambda cmd: "/fake/bin/" + cmd)
    assert main(["services", str(tmp_path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert "services" in payload
    assert "start_plan" in payload
    assert payload["actions"] == []


def test_cli_services_text(tmp_path, monkeypatch, capsys):
    put(tmp_path, "docker-compose.yml", COMPOSE)
    monkeypatch.setattr(orchestration.shutil, "which", lambda cmd: "/fake/bin/" + cmd)
    assert main(["services", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "Services:" in out
    assert "Start plan" in out