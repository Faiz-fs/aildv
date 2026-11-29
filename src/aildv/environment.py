"""Local environment discovery (v0.2.0, M4).

Read-only: AILDV reports which interpreter, test frameworks, manifests,
container configuration, services, and environment-variable *names* are
present, and recommends setup steps. It never installs anything, never starts
services, and never records environment-variable values. Missing dependencies
are reported as ``blocked`` (with a recommendation), never as ``failed``.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

from aildv.inspector import RepositoryInfo
from aildv.verification import _python_executable

_MAX_CONFIG_BYTES = 512_000

# Executables that provide a test runner, mapped to the framework label.
_RUNNER_EXECUTABLES = {
    "go": "Go tests",
    "dotnet": ".NET tests",
    "flutter": "Flutter tests",
    "mvn": "Java tests (Maven)",
    "gradle": "Java tests (Gradle)",
    "npm": "JavaScript tests (npm)",
    "pnpm": "JavaScript tests (pnpm)",
    "yarn": "JavaScript tests (yarn)",
    "bun": "JavaScript tests (bun)",
    "newman": "Postman/Newman",
    "jmeter": "JMeter",
}

_PYTHON = "Scripts/python.exe" if sys.platform == "win32" else "bin/python"


def _interpreter(root: Path) -> dict[str, Any]:
    """Select an interpreter and report where it came from (never runs it)."""
    if os.environ.get("AILDV_PYTHON"):
        source = "explicit (AILDV_PYTHON)"
    elif any((root / directory / _PYTHON).is_file() for directory in (".venv", "venv")):
        source = "local virtual environment"
    elif os.environ.get("VIRTUAL_ENV"):
        source = "active virtual environment"
    else:
        source = "system interpreter"
    return {"path": _python_executable(root), "source": source}


def _pytest_available(python: str, cwd: Path) -> tuple[bool | None, str | None]:
    """Probe pytest availability without importing application code."""
    probe = "import importlib.util; print(importlib.util.find_spec('pytest') is not None)"
    try:
        check = subprocess.run(
            [python, "-c", probe],
            cwd=str(cwd), capture_output=True, text=True, timeout=10,
            shell=False, check=False, errors="replace",
        )
    except (OSError, subprocess.TimeoutExpired):
        return None, "Cannot inspect pytest availability in the selected interpreter"
    if check.returncode != 0:
        return None, "Cannot inspect pytest availability in the selected interpreter"
    available = check.stdout.strip() == "True"
    return available, None if available else "pytest is not installed in the selected interpreter"


def _read_yaml(path: Path) -> Any:
    """Read a bounded, regular YAML file without following symlinks."""
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > _MAX_CONFIG_BYTES:
            return None
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError):
        return None


def _compose_services_and_env(root: Path, compose_files: list[str]) -> tuple[list[str], list[str]]:
    """Extract service names and environment-variable names (never values)."""
    services: set[str] = set()
    env_names: set[str] = set()
    for relative in compose_files:
        document = _read_yaml(root / relative)
        if not isinstance(document, dict):
            continue
        declared = document.get("services")
        if isinstance(declared, dict):
            services.update(str(name) for name in declared)
            for service in declared.values():
                if not isinstance(service, dict):
                    continue
                environment = service.get("environment")
                if isinstance(environment, dict):
                    env_names.update(str(key) for key in environment)
                elif isinstance(environment, list):
                    for item in environment:
                        if isinstance(item, str):
                            env_names.add(item.split("=", 1)[0])
    return sorted(services), sorted(env_names)


def _ci_variable_names(root: Path) -> list[str]:
    """Collect GitLab CI variable names (keys only, never values)."""
    for filename in (".gitlab-ci.yml", ".gitlab-ci.yaml"):
        document = _read_yaml(root / filename)
        if isinstance(document, dict):
            variables = document.get("variables")
            if isinstance(variables, dict):
                return sorted(str(key) for key in variables)
    return []


def discover_environment(
    root: Path,
    info: RepositoryInfo,
    projects: list[dict[str, Any]],
    package_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Report the local toolchain and what is missing, without changing it."""
    root = root.expanduser().resolve()
    interpreter = _interpreter(root)

    frameworks: list[dict[str, Any]] = []
    blocked: list[str] = []
    recommendations: list[str] = []

    if "pytest" in info.test_tools:
        available, reason = _pytest_available(interpreter["path"], root)
        frameworks.append({"name": "pytest", "available": available, "reason": reason})
        if available is not True:
            blocked.append("Python tests are blocked: pytest is unavailable in the selected interpreter")
            recommendations.append(
                "Install the project's test dependencies (for example "
                "`python -m pip install -r requirements.txt`) before running tests."
            )

    for executable, label in _RUNNER_EXECUTABLES.items():
        if shutil.which(executable) is None:
            continue
        frameworks.append({"name": label, "available": True, "reason": None})

    # A detected project whose runner is missing is blocked, not failed.
    for group in projects:
        language = group.get("language")
        required = {
            "Go": "go",
            "Java": "mvn",
            ".NET": "dotnet",
            "Flutter/Dart": "flutter",
        }.get(language)
        if required and shutil.which(required) is None:
            blocked.append(f"{language} verification is blocked: `{required}` is not on PATH")
            recommendations.append(f"Install the {language} SDK so `{required}` is available.")

    compose_files = info.matched_files.get("Docker Compose", [])
    services, compose_env = _compose_services_and_env(root, compose_files)
    env_names = sorted(set(compose_env) | set(_ci_variable_names(root)))

    docker_available = shutil.which("docker") is not None
    if compose_files and not docker_available:
        blocked.append("Docker Compose services cannot start: `docker` is not available")
        recommendations.append("Install and start Docker to run container-based integration tests.")

    manifests: list[str] = []
    for group in projects:
        for item in group.get("dependency_files", []):
            manifests.append(item["path"])
        if group.get("project_directory"):
            manifests.append(f"{group['project_directory']} (project root)")
    if package_config and (root / "package.json").is_file():
        manifests.append("package.json")
    manifests = sorted(set(manifests))

    return {
        "interpreter": interpreter,
        "test_frameworks": frameworks,
        "manifests": manifests,
        "docker": {
            "available": docker_available,
            "compose_files": compose_files,
            "services": services,
        },
        "env_var_names": env_names,
        "blocked": blocked,
        "setup_recommendations": recommendations,
        "note": "Names only: environment-variable values are never read or reported.",
    }