
"""Tests for AILDV's read-only repository inspector."""

import json

import pytest

from aildv.inspector import inspect_repository


@pytest.mark.parametrize(
    ("filename", "expected_language"),
    [
        ("go.mod", "Go"),
        ("pom.xml", "Java"),
        ("build.gradle", "Java"),
        ("example.csproj", ".NET"),
        ("pyproject.toml", "Python"),
        ("package.json", "Node.js"),
        ("pubspec.yaml", "Flutter/Dart"),
    ],
)
def test_detects_languages(tmp_path, filename, expected_language):
    (tmp_path / filename).write_text("", encoding="utf-8")

    result = inspect_repository(tmp_path)

    assert expected_language in result.languages


def test_detects_multiple_languages(tmp_path):
    (tmp_path / "go.mod").write_text("module example", encoding="utf-8")
    (tmp_path / "pom.xml").write_text("<project/>", encoding="utf-8")

    result = inspect_repository(tmp_path)

    assert "Go" in result.languages
    assert "Java" in result.languages


def test_detects_existing_test_infrastructure(tmp_path):
    tests = tmp_path / "tests"
    tests.mkdir()

    (tests / "handler_test.go").write_text("", encoding="utf-8")
    (tests / "api.postman_collection.json").write_text(
        "{}",
        encoding="utf-8",
    )
    (tests / "load.jmx").write_text("", encoding="utf-8")

    result = inspect_repository(tmp_path)

    assert "Go tests" in result.test_tools
    assert "Postman/Newman" in result.test_tools
    assert "JMeter" in result.test_tools


def test_detects_docker_and_gitlab(tmp_path):
    (tmp_path / "Dockerfile").write_text("", encoding="utf-8")
    (tmp_path / "docker-compose.yml").write_text("", encoding="utf-8")
    (tmp_path / ".gitlab-ci.yml").write_text("", encoding="utf-8")

    result = inspect_repository(tmp_path)

    assert "Docker" in result.infrastructure
    assert "Docker Compose" in result.infrastructure
    assert "GitLab CI" in result.infrastructure


def test_ignores_dependency_directories(tmp_path):
    node_modules = tmp_path / "node_modules"
    node_modules.mkdir()

    (node_modules / "go.mod").write_text("", encoding="utf-8")
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")

    result = inspect_repository(tmp_path)

    assert "Node.js" in result.languages
    assert "Go" not in result.languages


def test_inspection_does_not_modify_files(tmp_path):
    manifest = tmp_path / "go.mod"
    manifest.write_text("module example", encoding="utf-8")

    before = manifest.read_bytes()

    inspect_repository(tmp_path)

    assert manifest.read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["go.mod"]


def test_json_output_is_valid(tmp_path):
    (tmp_path / "go.mod").write_text("", encoding="utf-8")

    result = inspect_repository(tmp_path)
    data = json.loads(result.to_json())

    assert "Go" in data["languages"]
    assert data["files_scanned"] == 1


def test_invalid_directory_raises(tmp_path):
    missing = tmp_path / "does-not-exist"

    with pytest.raises(NotADirectoryError):
        inspect_repository(missing)


def test_scan_limit_is_reported(tmp_path):
    for index in range(5):
        (tmp_path / f"file_{index}.txt").write_text("", encoding="utf-8")

    result = inspect_repository(tmp_path, max_files=2)

    assert result.files_scanned == 2
    assert result.truncated is True


def test_unittest_suite_is_not_misidentified_as_pytest(tmp_path):
    app = tmp_path / "app"
    (app / "tests").mkdir(parents=True)
    (app / "requirements.txt").write_text("flask\n", encoding="utf-8")
    (app / "tests" / "test_routes.py").write_text(
        "import unittest\n\nclass RouteTests(unittest.TestCase):\n"
        "    def test_ok(self):\n        self.assertTrue(True)\n",
        encoding="utf-8",
    )
    (tmp_path / ".gitlab-ci.yml").write_text(
        'test:\n  script:\n    - cd app\n'
        '    - python -m unittest discover -s tests -p "test_*.py"\n',
        encoding="utf-8",
    )

    result = inspect_repository(tmp_path)

    assert "unittest" in result.test_tools
    assert "pytest" not in result.test_tools
    assert "app/tests/test_routes.py" in result.matched_files["unittest"]


def test_pytest_explicit_import_detected(tmp_path):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_example.py").write_text(
        "import pytest\n\n@pytest.mark.slow\ndef test_example():\n    assert True\n",
        encoding="utf-8",
    )

    result = inspect_repository(tmp_path)

    assert "pytest" in result.test_tools
    assert "unittest" not in result.test_tools


def test_mixed_python_frameworks_detected(tmp_path):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_unit.py").write_text(
        "from unittest import TestCase\nclass Tests(TestCase):\n    pass\n",
        encoding="utf-8",
    )
    (tests / "test_pytest.py").write_text("import pytest\n", encoding="utf-8")

    result = inspect_repository(tmp_path)

    assert {"unittest", "pytest"}.issubset(result.test_tools)


def test_python_test_filename_alone_is_not_framework_evidence(tmp_path):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_unknown.py").write_text(
        "def test_something():\n    assert True\n", encoding="utf-8"
    )

    result = inspect_repository(tmp_path)

    assert "pytest" not in result.test_tools
    assert "unittest" not in result.test_tools


def test_pyproject_without_pytest_configuration_does_not_imply_pytest(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "example"\nversion = "0.1.0"\n', encoding="utf-8"
    )
    (tmp_path / "test_app.py").write_text(
        "import unittest\n\nclass TestApp(unittest.TestCase):\n    pass\n",
        encoding="utf-8",
    )

    result = inspect_repository(tmp_path)

    assert "unittest" in result.test_tools
    assert "pytest" not in result.test_tools


def test_pyproject_explicit_pytest_config_detected(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "example"\nversion = "0.1.0"\n'
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n',
        encoding="utf-8",
    )

    result = inspect_repository(tmp_path)

    assert "pytest" in result.test_tools
