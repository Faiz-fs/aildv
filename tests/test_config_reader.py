
"""Tests for safe project configuration reading."""

import json

from aildv.config_reader import read_package_json


def test_missing_package_json(tmp_path):
    assert read_package_json(tmp_path) == {}


def test_detects_frameworks_and_scripts(tmp_path):
    package = {
        "name": "example-web",
        "packageManager": "pnpm@10.0.0",
        "dependencies": {
            "react": "^19.0.0",
            "vite": "^7.0.0",
        },
        "devDependencies": {
            "vitest": "^3.0.0",
        },
        "scripts": {
            "build": "vite build",
            "test": "vitest run",
        },
    }

    (tmp_path / "package.json").write_text(
        json.dumps(package),
        encoding="utf-8",
    )

    result = read_package_json(tmp_path)

    assert result["name"] == "example-web"
    assert result["package_manager"] == "pnpm@10.0.0"
    assert result["frameworks"] == ["React", "Vite"]
    assert result["test_tools"] == ["Vitest"]
    assert result["scripts"]["test"] == "vitest run"


def test_invalid_json_returns_error(tmp_path):
    (tmp_path / "package.json").write_text(
        "{invalid",
        encoding="utf-8",
    )

    result = read_package_json(tmp_path)

    assert "error" in result


def test_non_object_json_returns_error(tmp_path):
    (tmp_path / "package.json").write_text(
        "[]",
        encoding="utf-8",
    )

    result = read_package_json(tmp_path)

    assert result["error"] == "package.json must contain an object"


def test_invalid_dependency_types(tmp_path):
    package = {
        "dependencies": [],
        "devDependencies": None,
        "scripts": ["not", "a", "dictionary"],
    }

    (tmp_path / "package.json").write_text(
        json.dumps(package),
        encoding="utf-8",
    )

    result = read_package_json(tmp_path)

    assert result["frameworks"] == []
    assert result["scripts"] == {}


def test_does_not_follow_symlinks(tmp_path):
    actual = tmp_path / "actual.json"
    actual.write_text('{"name":"private"}', encoding="utf-8")

    link = tmp_path / "package.json"

    try:
        link.symlink_to(actual)
    except (OSError, NotImplementedError):
        return

    assert read_package_json(tmp_path) == {}


def test_does_not_modify_package_json(tmp_path):
    path = tmp_path / "package.json"
    path.write_text(
        '{"name":"test-project"}',
        encoding="utf-8",
    )

    original = path.read_bytes()

    read_package_json(tmp_path)

    assert path.read_bytes() == original

def test_detects_npm_from_lockfile(tmp_path):
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    (tmp_path / "package-lock.json").write_text("{}", encoding="utf-8")

    result = read_package_json(tmp_path)

    assert result["package_manager"] == "npm"


def test_explicit_package_manager_takes_priority(tmp_path):
    package = {"packageManager": "pnpm@10.0.0"}

    (tmp_path / "package.json").write_text(
        json.dumps(package),
        encoding="utf-8",
    )
    (tmp_path / "package-lock.json").write_text("{}", encoding="utf-8")

    result = read_package_json(tmp_path)

    assert result["package_manager"] == "pnpm@10.0.0"


def test_conflicting_lockfiles_are_ambiguous(tmp_path):
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    (tmp_path / "yarn.lock").write_text("", encoding="utf-8")
    (tmp_path / "pnpm-lock.yaml").write_text("", encoding="utf-8")

    result = read_package_json(tmp_path)

    assert result["package_manager"] is None