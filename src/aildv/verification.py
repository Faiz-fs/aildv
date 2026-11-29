"""Discover conservative verification commands; execute only with explicit opt-in."""

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from aildv.adapters import plan_verification
from aildv.diagnosis import classify_failure
from aildv.inspector import RepositoryInfo
from aildv.redaction import redact, redact_data


def verification_plan(
    root: Path, info: RepositoryInfo, projects: list[dict[str, Any]],
    package_config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Derive test commands from existing manifests, files and declared scripts.

    Delegates to the registered verification adapters and CI providers
    (see :mod:`aildv.adapters` and ``docs/EXTENDING.md``).
    """
    return plan_verification(root, info, projects, package_config)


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


def _runner_module(argv: list[str]) -> str | None:
    """Return the module of a `python -m <module>` command, else None."""
    if len(argv) >= 3 and argv[1] == "-m":
        return argv[2]
    return None


# Characters cmd.exe would reinterpret (command separators, pipes, redirects,
# escapes, variable/delayed expansion, grouping, quoting).
_CMD_METACHARACTERS = re.compile(r'[&|<>^%!()"\r\n`]')


def _batch_launch(resolved: str, argv: list[str]) -> list[str] | None:
    """Build a cmd.exe invocation for a Windows .bat/.cmd runner, or None.

    Windows cannot launch a batch file without a shell. AILDV only does so when
    the resolved path is shell-safe (no spaces or quotes) and every argument is
    free of cmd metacharacters, so nothing in the argument list can be
    reinterpreted by the shell. Otherwise the step is blocked.
    """
    if any(char in resolved for char in ' \t"'):
        return None
    if any(_CMD_METACHARACTERS.search(argument) for argument in argv):
        return None
    return ["cmd.exe", "/d", "/s", "/c", resolved, *argv[1:]]


def _missing_python_module(python: str, module: str, cwd: str) -> str | None:
    """Check a runner module's availability without importing application code.

    The module name is repr-quoted so a repository-controlled name cannot
    inject code into the probe.
    """
    probe = f"import importlib.util; print(importlib.util.find_spec({module!r}) is not None)"
    try:
        check = subprocess.run(
            [python, "-c", probe],
            cwd=cwd, capture_output=True, text=True, timeout=10,
            shell=False, check=False, errors="replace",
        )
    except (OSError, subprocess.TimeoutExpired):
        return "Cannot inspect module availability in the selected Python environment"
    if check.returncode != 0:
        return "Cannot inspect module availability in the selected Python environment"
    if check.stdout.strip() != "True":
        return f"Python module unavailable: {module} (selected interpreter)"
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
        passed = re.findall(r"\+(\d+)", tail)
        failed = re.findall(r"-(\d+):", tail)
        if passed:
            summary["passed"] = int(passed[-1])
        if failed:
            summary["failed"] = int(failed[-1])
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
        # The original plan argv, used for summary parsing and runner
        # detection so a launch substitution cannot change what we parse.
        plan_argv = list(argv)
        if argv and argv[0] in {"python", "python3"}:
            argv[0] = _python_executable(Path(step["cwd"]))
            result["argv"] = argv
            result["interpreter"] = argv[0]
        executable = argv[0]
        resolved = executable if Path(executable).is_file() else shutil.which(executable)
        if not resolved:
            result.update(status="blocked", reason=redact(f"Executable unavailable: {executable}"))
            results.append(redact_data(result))
            continue
        if sys.platform == "win32" and str(resolved).lower().endswith((".bat", ".cmd")):
            launch = _batch_launch(str(resolved), argv)
            if launch is None:
                result.update(
                    status="blocked",
                    reason=redact(
                        f"Batch runner cannot be launched safely: {Path(resolved).name} "
                        "(path or arguments contain shell metacharacters)"
                    ),
                )
                results.append(redact_data(result))
                continue
            argv = launch
            result["launched_via"] = "cmd.exe"
        runner_module = _runner_module(plan_argv)
        if runner_module and runner_module not in sys.stdlib_module_names:
            # A missing third-party runner module is blocked, never failed.
            reason = _missing_python_module(executable, runner_module, step["cwd"])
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
            missing_match = (
                re.search(r"No module named '?([\w.]+)'?", output)
                if completed.returncode != 0 and runner_module else None
            )
            safe_output = redact(output)
            status = "blocked" if missing_match else (
                "passed" if completed.returncode == 0 else "failed"
            )
            result.update(
                status=status,
                exit_code=completed.returncode,
                duration_seconds=round(time.monotonic() - started, 2),
                output=safe_output,
                summary=_parse_test_summary(plan_argv, safe_output),
            )
            if status == "failed":
                # Separate an infrastructure problem from a real test failure.
                result["failure_kind"] = classify_failure(safe_output)
            if missing_match:
                result["reason"] = (
                    f"Python module unavailable: {missing_match.group(1)} "
                    "(selected interpreter)"
                )
        except subprocess.TimeoutExpired:
            result.update(status="timed-out", duration_seconds=timeout)
        except OSError as exc:
            result.update(
                status="blocked",
                reason=f"Cannot execute local check: {type(exc).__name__}",
            )
        results.append(redact_data(result))
    return results
