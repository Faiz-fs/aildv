"""Reliability and extensibility regression checks (v0.8.0)."""

import json
import subprocess
from types import SimpleNamespace

import pytest

from aildv import adapters, verification
from aildv.cache import read_cache, repo_signature, write_cache
from aildv.cli import main
from aildv.inspector import inspect_repository
from aildv.verification import verification_plan


def put(root, relative, content=""):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_cache_hit_and_invalidation(tmp_path):
    put(tmp_path, "go.mod", "module example\n")
    signature = repo_signature(tmp_path)
    write_cache(tmp_path, "inspect", {"value": 1})
    assert read_cache(tmp_path, "inspect") == {"value": 1}
    # A changed file changes the signature and invalidates the entry.
    put(tmp_path, "app/main.go", "package main\n")
    assert repo_signature(tmp_path) != signature
    assert read_cache(tmp_path, "inspect") is None


def test_malformed_cache_file_is_empty(tmp_path):
    put(tmp_path, ".aildv/cache.json", "{not json")
    assert read_cache(tmp_path, "inspect") is None


def test_malformed_configs_do_not_crash(tmp_path, capsys):
    put(tmp_path, "go.mod", "module example\n")
    put(tmp_path, ".gitlab-ci.yml", "::: not valid yaml :::\n")
    put(tmp_path, "package.json", "{invalid json")
    put(tmp_path, "pyproject.toml", "this is = not = toml\n")
    put(tmp_path, "docker-compose.yml", "services: [not, a, mapping]\n")
    for command in (["inspect", "--json"], ["verify", "--json"], ["env", "--json"],
                    ["services", "--json"], ["db", "--json"]):
        assert main([command[0], str(tmp_path), *command[1:]]) == 0
        capsys.readouterr()


def test_interrupted_run_never_reports_success(tmp_path, monkeypatch):
    monkeypatch.setattr(verification, "_python_executable", lambda cwd: verification.sys.executable)

    def fake_run(argv, **kwargs):
        if argv[1] == "-c":
            return SimpleNamespace(returncode=0, stdout="True\n", stderr="")
        raise KeyboardInterrupt

    monkeypatch.setattr(subprocess, "run", fake_run)
    step = {"name": "Python tests", "argv": ["python", "-m", "pytest", "-q"],
            "cwd": str(tmp_path), "status": "planned"}
    with pytest.raises(KeyboardInterrupt):
        verification.execute_plan([step])


def test_verify_payload_has_schema_version(tmp_path, capsys):
    put(tmp_path, "go.mod", "module example\n")
    assert main(["verify", str(tmp_path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == 1
    assert payload["command"] == "verify"
    assert "steps" in payload


def test_custom_verification_adapter_is_used(tmp_path, monkeypatch):
    put(tmp_path, "go.mod", "module example\n")

    class CustomAdapter:
        name = "custom"

        def plan(self, root, info, projects, package_config):
            return [{"name": "Custom check", "argv": ["custom", "check"],
                     "cwd": str(root), "status": "planned", "category": "local-unit"}]

    monkeypatch.setattr(adapters, "VERIFICATION_ADAPTERS", [*adapters.VERIFICATION_ADAPTERS, CustomAdapter()])
    steps = verification_plan(tmp_path, inspect_repository(tmp_path), [])
    assert any(step["name"] == "Custom check" for step in steps)


def test_custom_ci_provider_is_used(tmp_path, monkeypatch):
    put(tmp_path, "go.mod", "module example\n")

    class CustomProvider:
        name = "custom-ci"

        def files(self):
            return ("custom-ci.yml",)

        def discover(self, root):
            return [{"name": "Custom CI", "argv": ["go", "test", "./..."],
                     "cwd": str(root), "status": "planned", "category": "local-unit"}]

    monkeypatch.setattr(adapters, "CI_PROVIDERS", [*adapters.CI_PROVIDERS, CustomProvider()])
    steps = adapters.discover_ci_checks(tmp_path)
    assert any(step["name"] == "Custom CI" for step in steps)


def test_framework_detector_registry(tmp_path):
    put(tmp_path, "go.mod", "module example\n")
    put(tmp_path, "package.json", "{}")
    info = inspect_repository(tmp_path)
    found = adapters.detect_frameworks(tmp_path, info)
    assert "Go" in found and "Node.js" in found


def test_nested_gradle_build_root_is_planned(tmp_path):
    """A Gradle build nested below the root must still produce a test step."""
    put(tmp_path, "lensapi/build.gradle", "plugins {}\n")
    put(tmp_path, "lensapi/src/test/java/AppTest.java", "class AppTest {}\n")
    info = inspect_repository(tmp_path)
    steps = verification_plan(tmp_path, info, [])
    gradle = next((step for step in steps if step["name"] == "Gradle tests"), None)
    assert gradle is not None
    assert gradle["argv"] == ["gradle", "test"]
    assert gradle["cwd"] == str(tmp_path / "lensapi")


def test_nested_maven_build_root_is_planned(tmp_path):
    put(tmp_path, "service/pom.xml", "<project/>\n")
    put(tmp_path, "service/src/test/java/AppTest.java", "class AppTest {}\n")
    info = inspect_repository(tmp_path)
    steps = verification_plan(tmp_path, info, [])
    maven = next((step for step in steps if step["name"] == "Maven tests"), None)
    assert maven is not None
    assert maven["cwd"] == str(tmp_path / "service")