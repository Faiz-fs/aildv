"""Docs impact, traceability, completion report, and history (v0.7.0)."""

import json

from aildv.cli import main
from aildv.component_classifier import classify_components
from aildv.feature import feature_plan
from aildv.inspector import inspect_repository
from aildv.project_reader import read_projects
from aildv.traceability import (
    completion_report,
    doc_impact,
    read_history,
    record_history,
    traceability,
)


def put(root, relative, content=""):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def build(root):
    info = inspect_repository(root)
    projects = read_projects(root)
    return info, projects, classify_components(info, projects)


def test_doc_impact_flags_referencing_docs(tmp_path):
    put(tmp_path, "go.mod", "module example\n")
    put(tmp_path, "app/handler.go", "package main\n")
    put(tmp_path, "docs/handler.md", "The handler package handles requests.\n")
    put(tmp_path, "docs/unrelated.md", "Nothing to see here.\n")
    _, _, classification = build(tmp_path)
    impacts = doc_impact(tmp_path, classification, ["app/handler.go"])
    docs = {impact["doc"] for impact in impacts}
    assert "docs/handler.md" in docs
    assert "docs/unrelated.md" not in docs


def test_traceability_links_requirement_files_evidence(tmp_path):
    put(tmp_path, "go.mod", "module example\n")
    put(tmp_path, "app/handler.go", "package main\n")
    put(tmp_path, "tests/handler_test.go", "package tests\n")
    info, projects, classification = build(tmp_path)
    plan = feature_plan(tmp_path, "update the handler", info, projects, classification)
    trace = traceability(tmp_path, "update the handler", plan, classification)
    assert trace["requirement"] == "update the handler"
    assert "app/handler.go" in trace["files"]
    assert trace["evidence"]["commands"]
    assert trace["unknowns"]


def test_completion_report_separates_observed_from_claimed():
    trace = {
        "requirement": "x",
        "files": [],
        "unknowns": [],
        "evidence": {"observed": [
            {"name": "Python tests", "status": "passed", "category": "local-unit", "exit_code": 0},
        ]},
    }
    report = completion_report(trace, claims=[{"agent": "claude", "claim": "done"}])
    assert report["status"] == "verified"
    assert report["observed_evidence"][0]["status"] == "passed"
    assert report["claimed_evidence"][0]["claim"] == "done"
    assert "not verification" in report["note"]


def test_completion_report_failing_status():
    trace = {"requirement": "x", "files": [], "unknowns": [],
             "evidence": {"observed": [{"name": "t", "status": "failed"}]}}
    assert completion_report(trace)["status"] == "failing"


def test_completion_report_not_verified_without_runs():
    trace = {"requirement": "x", "files": [], "unknowns": [], "evidence": {"observed": []}}
    assert completion_report(trace)["status"] == "not-verified"


def test_history_round_trip_is_redacted(tmp_path):
    payload = {"executed": True, "steps": [
        {"name": "Python tests", "status": "passed", "category": "local-unit",
         "output": "Authorization: Bearer secret-value"},
    ]}
    record_history(tmp_path, payload)
    history = read_history(tmp_path)
    assert len(history) == 1
    assert history[0]["steps"][0]["name"] == "Python tests"
    raw = (tmp_path / ".aildv" / "history.json").read_text(encoding="utf-8")
    assert "secret-value" not in raw


def test_history_is_capped(tmp_path):
    for _ in range(60):
        record_history(tmp_path, {"executed": True, "steps": []})
    assert len(read_history(tmp_path)) == 50


def test_cli_trace_json(tmp_path, capsys):
    put(tmp_path, "go.mod", "module example\n")
    put(tmp_path, "app/handler.go", "package main\n")
    assert main(["trace", "update the handler", str(tmp_path), "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["requirement"] == "update the handler"
    assert "completion" in report


def test_cli_history_json(tmp_path, capsys):
    payload = {"executed": True, "steps": [{"name": "t", "status": "passed"}]}
    record_history(tmp_path, payload)
    assert main(["history", str(tmp_path), "--json"]) == 0
    records = json.loads(capsys.readouterr().out)
    assert records[0]["steps"][0]["name"] == "t"


def test_cli_verify_history_records(tmp_path):
    put(tmp_path, "go.mod", "module example\n")
    assert main(["verify", str(tmp_path), "--history"]) == 0
    assert read_history(tmp_path)