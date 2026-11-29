"""Discover conservative verification commands; execute only with explicit opt-in."""

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from aildv.ci_reader import discover_gitlab_checks
from aildv.diagnosis import classify_failure
from aildv.inspector import RepositoryInfo
from aildv.redaction import redact, redact_data


def verification_plan(
    root: Path, info: RepositoryInfo, projects: list[dict[str, Any]],
    package_config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Derive test commands from existing manifests, files and declared scripts."""
    steps: list[dict[str, Any]] = []

    def add(name: str, argv: list[str], cwd: Path | None = None) -> None:
        workdir = cwd or root
        key = (tuple(argv), str(workdir))
        if not any((tuple(step["argv"]), step["cwd"]) == key for step in steps):
            steps.append(
                {"name": name, "argv": argv, "cwd": str(workdir), "status": "planned", "category": "local-unit"}
            )

    if "Go tests" in info.test_tools and (root / "go.mod").is_file():
        add("Go tests", ["go", "test", "./..."])

    if "Flutter tests" in info.test_tools and (root / "pubspec.yaml").is_file():
        add("Flutter tests", ["flutter", "test"])

    if "pytest" in info.test_tools and (
        (root / "pyproject.toml").is_file() or (root / "pytest.ini").is_file()
    ):
        add("Python tests", ["python", "-m", "pytest", "-q"])

    if package_config and (root / "package.json").is_file():
        scripts = package_config.get("scripts", {})
        manager = str(package_config.get("package_manager") or "npm").split("@")[0]
        if manager in {"npm", "pnpm", "yarn", "bun"}:
            for name in ("test", "lint", "typecheck"):
                if name in scripts:
                    if manager == "npm":
                        cmd = ["npm", "run", name]
                    else:
                        cmd = [manager, "run", name]
                    add(f"JavaScript {name}", cmd)

    for group in projects:
        if group.get("language") == ".NET":
            for detail in group.get("project_details", []):
                if detail.get("is_test_project"):
                    path = root / detail["path"]
                    if path.is_file():
                        add(".NET tests", ["dotnet", "test", str(path)])
        elif group.get("language") == "Java":
            if (root / "pom.xml").is_file() and "Java tests" in info.test_tools:
                wrapper = root / ("mvnw.cmd" if sys.platform == "win32" else "mvnw")
                add("Maven tests", [str(wrapper), "test"] if wrapper.is_file() else ["mvn", "test"])
            elif any((root / file).is_file() for file in ("build.gradle", "build.gradle.kts")) and "Java tests" in info.test_tools:
                wrapper = root / ("gradlew.bat" if sys.platform == "win32" else "gradlew")
                add("Gradle tests", [str(wrapper), "test"] if wrapper.is_file() else ["gradle", "test"])

    for candidate in discover_gitlab_checks(root):
        if candidate["status"] != "planned":
            steps.append(candidate)
            continue
        key = (tuple(candidate["argv"]), candidate["cwd"])
        if not any((tuple(step["argv"]), step["cwd"]) == key for step in steps):
            steps.append(candidate)
    return steps


def _python_executable(cwd: Path) -> str:
    """Select a local interpreter, without invoking repository scripts."""
    configured = os.environ.get("AILDV_PYTHON")
    if configured:
        return configured

    executable = "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
    for directory in (".venv", "venv"):
        candidate = cwd / directory / executable
        if candidate.is_file():
            return str(candidate)

    active = os.environ.get("VIRTUAL_ENV")
    if active:
        candidate = Path(active) / executable
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def _missing_python_module(python: str, module: str, cwd: str) -> str | None:
    """Check a runner's availability without importing application code."""
    # Only the known pytest runner is probed. This command does not import pytest.
    if module != "pytest":
        return None
    try:
        probe = "import importlib.util; print(importlib.util.find_spec('pytest') is not None)"
        check = subprocess.run(
            [python, "-c", probe],
            cwd=cwd, capture_output=True, text=True, timeout=10,
            shell=False, check=False, errors="replace",
        )
    except (OSError, subprocess.TimeoutExpired):
        return "Cannot inspect pytest availability in the selected Python environment"
    if check.returncode != 0:
        return "Cannot inspect pytest availability in the selected Python environment"
    if check.stdout.strip() != "True":
        return "Python module unavailable: pytest (selected interpreter)"
    return None


def _parse_test_summary(argv: list[str], output: str) -> dict[str, Any] | None:
    """Best-effort parse of a runner's own summary; never invents counts.

    Returns a uniform dict of counts (None where the runner does not report
    them) plus the matched detail line, or None when no summary was found.
    """
    tail = output[-4000:]
    summary: dict[str, Any] = {
        "runner": None, "passed": None, "failed": None,
        "skipped": None, "errors": None, "detail": None,
    }

    def count(name: str) -> int | None:
        match = re.search(rf"(\d+)\s+{name}\b", tail)
        return int(match.group(1)) if match else None

    if len(argv) >= 3 and argv[1:3] == ["-m", "pytest"]:
        summary["runner"] = "pytest"
        summary.update(
            passed=count("passed"), failed=count("failed"),
            skipped=count("skipped"), errors=count("errors?"),
        )
        line = re.search(r"(?m)^.*\b\d+\s+(?:passed|failed|error).*$", tail)
        summary["detail"] = line.group(0).strip() if line else None
    elif len(argv) >= 3 and argv[1:3] == ["-m", "unittest"]:
        summary["runner"] = "unittest"
        ran = re.search(r"Ran (\d+) tests?", tail)
        if ran:
            total = int(ran.group(1))
            failed = re.search(r"failures=(\d+)", tail)
            errors = re.search(r"errors=(\d+)", tail)
            summary.update(
                passed=total - int(failed.group(1) if failed else 0)
                - int(errors.group(1) if errors else 0),
                failed=int(failed.group(1)) if failed else 0,
                errors=int(errors.group(1)) if errors else 0,
            )
        summary["detail"] = "OK" if re.search(r"(?m)^OK\b", tail) else None
    elif argv[:2] == ["go", "test"]:
        summary["runner"] = "go"
        ok = len(re.findall(r"(?m)^ok\s", tail))
        failed = len(re.findall(r"(?m)^(?:FAIL|---\s+FAIL)", tail))
        summary["detail"] = f"{ok} package(s) ok, {failed} failing" if (ok or failed) else None
    elif argv[:2] == ["dotnet", "test"]:
        summary["runner"] = "dotnet"
        match = re.search(r"Failed:\s*(\d+),\s*Passed:\s*(\d+),\s*Skipped:\s*(\d+)", tail)
        if match:
            summary.update(
                failed=int(match.group(1)), passed=int(match.group(2)),
                skipped=int(match.group(3)), detail=match.group(0),
            )
    elif argv[:2] == ["flutter", "test"]:
        summary["runner"] = "flutter"
        if "All tests passed" in tail:
            summary["detail"] = "All tests passed"
        elif "Some tests failed" in tail:
            summary["detail"] = "Some tests failed"

    if summary["runner"] is None or all(
        summary[key] is None for key in ("passed", "failed", "skipped", "errors", "detail")
    ):
        return None
    return summary


def execute_plan(steps: list[dict[str, Any]], timeout: int = 300) -> list[dict[str, Any]]:
    """Run explicitly approved checks; unavailable runners are blocked, not failed."""
    results = []
    for step in steps:
        result = dict(step)
        if step.get("status") == "approval-required":
            # Classified but not auto-run: never executed, even with --run.
            result.setdefault("reason", "Requires approval before execution; not auto-run")
            results.append(redact_data(result))
            continue
        if step.get("status") != "planned" or not step.get("argv"):
            results.append(redact_data(result))
            continue
        argv = list(step["argv"])
        if argv and argv[0] in {"python", "python3"}:
            argv[0] = _python_executable(Path(step["cwd"]))
            result["argv"] = argv
            result["interpreter"] = argv[0]
        executable = argv[0]
        if not (Path(executable).is_file() or shutil.which(executable)):
            result.update(status="blocked", reason=redact(f"Executable unavailable: {executable}"))
            results.append(redact_data(result))
            continue
        if len(argv) >= 3 and argv[1:3] == ["-m", "pytest"]:
            reason = _missing_python_module(executable, "pytest", step["cwd"])
            if reason:
                result.update(status="blocked", reason=reason)
                results.append(redact_data(result))
                continue
        started = time.monotonic()
        try:
            completed = subprocess.run(
                argv, cwd=step["cwd"], capture_output=True, text=True,
                timeout=timeout, shell=False, check=False, errors="replace",
            )
            output = (completed.stdout + completed.stderr)[-6000:]
            missing = completed.returncode != 0 and (
                "No module named pytest" in output or "No module named 'pytest'" in output
            ) and len(argv) >= 3 and argv[1:3] == ["-m", "pytest"]
            safe_output = redact(output)
            status = "blocked" if missing else (
                "passed" if completed.returncode == 0 else "failed"
            )
            result.update(
                status=status,
                exit_code=completed.returncode,
                duration_seconds=round(time.monotonic() - started, 2),
                output=safe_output,
                summary=_parse_test_summary(argv, safe_output),
            )
            if status == "failed":
                # Separate an infrastructure problem from a real test failure.
                result["failure_kind"] = classify_failure(safe_output)
            if missing:
                result["reason"] = "Python module unavailable: pytest (selected interpreter)"
        except subprocess.TimeoutExpired:
            result.update(status="timed-out", duration_seconds=timeout)
        except OSError as exc:
            result.update(
                status="blocked",
                reason=f"Cannot execute local check: {type(exc).__name__}",
            )
        results.append(redact_data(result))
    return results
