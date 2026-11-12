
"""Tests for cross-language project configuration discovery."""

import pytest

from aildv.project_reader import (
    read_dotnet,
    read_flutter,
    read_go,
    read_java,
    read_projects,
    read_python,
)


def test_go_module(tmp_path):
    (tmp_path / "go.mod").write_text(
        "module github.com/example/api\n\ngo 1.24\n",
        encoding="utf-8",
    )

    result = read_go(tmp_path)

    assert result["module"] == "github.com/example/api"
    assert result["version"] == "1.24"
    assert result["test_command"] == "go test ./..."


@pytest.mark.parametrize(
    ("filename", "build_system"),
    [
        ("pom.xml", "Maven"),
        ("build.gradle", "Gradle"),
        ("build.gradle.kts", "Gradle"),
    ],
)
def test_java_build_system(tmp_path, filename, build_system):
    (tmp_path / filename).write_text("sample", encoding="utf-8")

    result = read_java(tmp_path)

    assert result["build_system"] == build_system


def test_gradle_wrapper(tmp_path):
    (tmp_path / "build.gradle").write_text("", encoding="utf-8")
    (tmp_path / "gradlew").write_text("", encoding="utf-8")

    result = read_java(tmp_path)

    assert result["test_command"] == "./gradlew test"


def test_dotnet_framework(tmp_path):
    (tmp_path / "Example.csproj").write_text(
        "<Project><PropertyGroup>"
        "<TargetFramework>net10.0</TargetFramework>"
        "</PropertyGroup></Project>",
        encoding="utf-8",
    )

    result = read_dotnet(tmp_path)

    assert result["frameworks"] == ["net10.0"]
    assert result["projects"] == ["Example.csproj"]


def test_dotnet_multi_targeting(tmp_path):
    (tmp_path / "Example.csproj").write_text(
        "<Project><PropertyGroup>"
        "<TargetFrameworks>net8.0;net10.0</TargetFrameworks>"
        "</PropertyGroup></Project>",
        encoding="utf-8",
    )

    result = read_dotnet(tmp_path)

    assert result["frameworks"] == ["net10.0", "net8.0"]


def test_invalid_dotnet_xml(tmp_path):
    (tmp_path / "Example.csproj").write_text(
        "<Project><Invalid>",
        encoding="utf-8",
    )

    result = read_dotnet(tmp_path)

    assert result["frameworks"] == []


def test_python_project(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nrequires-python = ">=3.12"\n',
        encoding="utf-8",
    )

    result = read_python(tmp_path)

    assert result["name"] == "demo"
    assert result["requires_python"] == ">=3.12"


def test_invalid_python_toml(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        "[invalid",
        encoding="utf-8",
    )

    assert read_python(tmp_path) is None


def test_flutter_project(tmp_path):
    (tmp_path / "pubspec.yaml").write_text(
        "name: hisaab\nversion: 1.1.0+2\n",
        encoding="utf-8",
    )

    result = read_flutter(tmp_path)

    assert result["name"] == "hisaab"
    assert result["version"] == "1.1.0+2"
    assert result["test_command"] == "flutter test"


def test_mixed_language_repository(tmp_path):
    (tmp_path / "go.mod").write_text(
        "module example\n\ngo 1.24\n",
        encoding="utf-8",
    )
    (tmp_path / "pom.xml").write_text(
        "<project/>",
        encoding="utf-8",
    )

    results = read_projects(tmp_path)
    languages = {item["language"] for item in results}

    assert languages == {"Go", "Java"}


def test_empty_repository(tmp_path):
    assert read_projects(tmp_path) == []


def test_oversized_manifest(tmp_path):
    (tmp_path / "go.mod").write_text(
        "x" * 1_000_001,
        encoding="utf-8",
    )

    assert read_go(tmp_path) is None


def test_does_not_modify_manifest(tmp_path):
    path = tmp_path / "go.mod"
    path.write_text("module example\n", encoding="utf-8")

    before = path.read_bytes()

    read_projects(tmp_path)

    assert path.read_bytes() == before
