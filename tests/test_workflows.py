"""End-to-end CLI and cross-language regression coverage."""

import json

import pytest

from aildv.cli import main
from aildv.component_classifier import classify_components
from aildv.config_reader import read_package_json
from aildv.inspector import inspect_repository
from aildv.onboarding import make_documents, write_documents
from aildv.project_reader import read_projects
from aildv.verification import verification_plan


def put(root, relative, content=""):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def inspect(root):
    info = inspect_repository(root)
    projects = read_projects(root)
    return info, projects, classify_components(info, projects)


def test_dotnet_unique_web_app_and_test_relationship(tmp_path):
    put(tmp_path, "emsiauth/emsiauth.csproj", '<Project Sdk="Microsoft.NET.Sdk.Web"><PropertyGroup><TargetFramework>net10.0</TargetFramework></PropertyGroup></Project>')
    put(tmp_path, "datatransfer/datatransfer.csproj", '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType></PropertyGroup></Project>')
    put(tmp_path, "Tests/Tests.csproj", '<Project Sdk="Microsoft.NET.Sdk"><ItemGroup><ProjectReference Include="../emsiauth/emsiauth.csproj"/></ItemGroup></Project>')
    info, projects, classification = inspect(tmp_path)
    assert classification["primary_project"]["path"] == "emsiauth"
    details = projects[0]["project_details"]
    assert next(p for p in details if p["path"].startswith("Tests"))["is_test_project"]
    assert next(p for p in details if p["path"].startswith("Tests"))["project_references"] == ["../emsiauth/emsiauth.csproj"]
    assert any(s["name"] == ".NET tests" for s in verification_plan(tmp_path, info, projects))


def test_dotnet_multiple_web_apps_ambiguous(tmp_path):
    for name in ("alpha", "beta"):
        put(tmp_path, f"{name}/{name}.csproj", '<Project Sdk="Microsoft.NET.Sdk.Web" />')
    assert inspect(tmp_path)[2]["primary_project"] is None


@pytest.mark.parametrize(("files", "expected"), [
    ({"go.mod": "module example", "app/main.go": "package main", "tests/main_test.go": "package tests"}, "."),
    ({"lensapi/build.gradle": "plugins {}", "lensapi/src/main/java/App.java": "class App {}"}, "lensapi"),
    ({"pubspec.yaml": "name: mobile", "android/app/build.gradle": "plugins {}", "lib/main.dart": "void main() {}"}, "."),
    ({"package.json": '{"name":"web","dependencies":{"react":"*","vite":"*"}}', "src/App.jsx": "export default {}"}, "."),
])
def test_primary_across_ecosystems(tmp_path, files, expected):
    for name, content in files.items():
        put(tmp_path, name, content)
    assert inspect(tmp_path)[2]["primary_project"]["path"] == expected


def test_generated_and_vendor_code_not_classified_as_application(tmp_path):
    put(tmp_path, "pubspec.yaml", "name: mobile")
    put(tmp_path, "ios/Flutter/ephemeral/plugin.dart", "")
    put(tmp_path, "android/app/src/main/java/io/flutter/plugins/Registry.java", "")
    put(tmp_path, "lib/main.dart", "")
    info, _, classification = inspect(tmp_path)
    paths = {c["path"] for c in classification["components"]}
    assert "lib" in paths
    assert "ios/Flutter/ephemeral" not in paths
    assert "android/app/src/main/java/io/flutter/plugins" not in paths
    assert "Java source" not in info.matched_files


def test_wwwroot_vendor_exclusion_preserves_owned_js(tmp_path):
    put(tmp_path, "app/app.csproj", "<Project />")
    put(tmp_path, "app/wwwroot/lib/jquery/jquery.js", "")
    put(tmp_path, "app/wwwroot/js/site.js", "")
    info, _, result = inspect(tmp_path)
    assert info.matched_files["JavaScript source"] == ["app/wwwroot/js/site.js"]
    assert all("jquery" not in c["path"] for c in result["components"])


def test_init_dry_run_does_not_write(tmp_path, capsys):
    put(tmp_path, "go.mod", "module example")
    assert main(["init", str(tmp_path), "--dry-run"]) == 0
    assert "AGENTS.md" in capsys.readouterr().out
    assert not (tmp_path / "AGENTS.md").exists()


def test_init_writes_and_preserves_user_docs(tmp_path):
    put(tmp_path, "go.mod", "module example")
    assert main(["init", str(tmp_path)]) == 0
    assert (tmp_path / "AGENTS.md").exists()
    original = (tmp_path / "AGENTS.md").read_text()
    put(tmp_path, "AGENTS.md", "my instructions")
    assert main(["init", str(tmp_path)]) == 0
    assert (tmp_path / "AGENTS.md").read_text() == "my instructions"
    assert main(["init", str(tmp_path), "--force"]) == 0
    assert (tmp_path / "AGENTS.md").read_text() == original


def test_init_refuses_symlink_target(tmp_path):
    put(tmp_path, "go.mod", "module example")
    outside = tmp_path.parent / (tmp_path.name + "-outside")
    outside.mkdir(exist_ok=True)
    try:
        (tmp_path / "ai").symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation requires privileges on this platform")
    info, projects, result = inspect(tmp_path)
    documents = make_documents(tmp_path, info, result, projects)
    with pytest.raises(ValueError, match="non-local"):
        write_documents(tmp_path, documents)


def test_verify_preview_never_runs_scripts(tmp_path, capsys):
    put(tmp_path, "package.json", json.dumps({"scripts": {"test": "echo should-not-run"}}))
    assert main(["verify", str(tmp_path)]) == 0
    stdout = capsys.readouterr().out
    assert "not executed" in stdout
    assert "npm run test" in stdout
    assert "should-not-run" not in stdout


def test_verify_reacts_to_existing_tests(tmp_path):
    put(tmp_path, "go.mod", "module example")
    put(tmp_path, "handler_test.go", "")
    info, projects, _ = inspect(tmp_path)
    steps = verification_plan(tmp_path, info, projects, read_package_json(tmp_path))
    assert steps[0]["argv"] == ["go", "test", "./..."]
    assert steps[0]["status"] == "planned"


def test_inspect_json_always_contains_classification(tmp_path, capsys):
    put(tmp_path, "go.mod", "module example")
    assert main(["inspect", str(tmp_path), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["classification"]["primary_project"]["path"] == "."
    assert result["classification"]["project_map"][0]["path"] == "."


def test_inspection_hides_secret_in_declared_script(tmp_path, capsys):
    put(tmp_path, "package.json", json.dumps({
        "name": "example", "scripts": {"test": "curl --token temporary-secret"},
    }))
    assert main(["inspect", str(tmp_path), "--json"]) == 0
    output = capsys.readouterr().out
    assert "temporary-secret" not in output
    assert "[REDACTED]" in output
