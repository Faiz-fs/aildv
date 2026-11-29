"""Deterministic feature impact analysis regression checks (v0.2.0, M3)."""

import json

from aildv.cli import main
from aildv.component_classifier import classify_components
from aildv.feature import feature_context, feature_plan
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
    classification = classify_components(info, projects)
    return info, projects, classification


def test_plan_reports_affected_files_and_unknowns(tmp_path):
    put(tmp_path, "go.mod", "module example\n")
    put(tmp_path, "app/handler.go", "package main\n")
    put(tmp_path, "tests/handler_test.go", "package tests\n")
    put(tmp_path, "docs/openapi.yml", "openapi: 3.0.0\n")
    info, projects, classification = build(tmp_path)
    report = feature_plan(tmp_path, "add caching to the handler", info, projects, classification)

    assert "app/handler.go" in report["relevant_source_files"]
    assert "tests/handler_test.go" in report["tests"]
    assert "docs/openapi.yml" in report["api_definitions"]
    assert report["verification_commands"]
    assert report["unknowns"]
    assert any("confirm intent" in note for note in report["unknowns"])


def test_plan_never_invents_requirements(tmp_path):
    put(tmp_path, "go.mod", "module example\n")
    info, projects, classification = build(tmp_path)
    report = feature_plan(tmp_path, "zzzz nonexistent keyword", info, projects, classification)
    assert any("confirm intent" in note for note in report["unknowns"])
    # No fabricated files: unmatched requests yield empty ranked lists.
    assert report["relevant_source_files"] == []


def test_plan_flags_ambiguous_primary(tmp_path):
    put(tmp_path, "go.mod", "module example\n")
    put(tmp_path, "service/pom.xml", "<project/>\n")
    info, projects, classification = build(tmp_path)
    report = feature_plan(tmp_path, "change the service", info, projects, classification)
    assert any("ambiguous" in note for note in report["unknowns"])


def test_plan_is_deterministic(tmp_path):
    put(tmp_path, "go.mod", "module example\n")
    put(tmp_path, "app/handler.go", "package main\n")
    info, projects, classification = build(tmp_path)
    first = feature_plan(tmp_path, "update handler", info, projects, classification)
    second = feature_plan(tmp_path, "update handler", info, projects, classification)
    assert first == second


def test_context_is_small_and_deterministic(tmp_path):
    for index in range(60):
        put(tmp_path, f"app/file{index}.go", "package main\n")
    put(tmp_path, "go.mod", "module example\n")
    info, projects, classification = build(tmp_path)
    context = feature_context(tmp_path, "update handler", info, projects, classification)
    assert len(context["read_first"]) <= 25
    assert context == feature_context(tmp_path, "update handler", info, projects, classification)
    assert "verification_commands" in context
    assert "notes" in context


def test_cli_feature_plan_json(tmp_path, capsys):
    put(tmp_path, "go.mod", "module example\n")
    put(tmp_path, "app/handler.go", "package main\n")
    assert main(["feature", "plan", "add caching", str(tmp_path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["request"] == "add caching"
    assert "likely_components" in payload
    assert "unknowns" in payload


def test_cli_feature_context_json(tmp_path, capsys):
    put(tmp_path, "go.mod", "module example\n")
    assert main(["feature", "context", "add caching", str(tmp_path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert "read_first" in payload
    assert "notes" in payload


def test_cli_feature_plan_text(tmp_path, capsys):
    put(tmp_path, "go.mod", "module example\n")
    put(tmp_path, "app/handler.go", "package main\n")
    assert main(["feature", "plan", "add caching to handler", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "Likely components" in out
    assert "Unknowns" in out