"""Regression coverage for selected Python environments and blocked runners."""

import subprocess
from types import SimpleNamespace

from aildv import verification


def _step(root):
    return {"name": "Python tests", "argv": ["python", "-m", "pytest", "-q"],
            "cwd": str(root), "status": "planned"}


def test_prefers_repository_virtualenv(tmp_path, monkeypatch):
    executable = "Scripts/python.exe" if verification.sys.platform == "win32" else "bin/python"
    local = tmp_path / ".venv" / executable
    local.parent.mkdir(parents=True)
    local.touch()
    monkeypatch.delenv("AILDV_PYTHON", raising=False)
    assert verification._python_executable(tmp_path) == str(local)


def test_explicit_interpreter_has_priority(tmp_path, monkeypatch):
    monkeypatch.setenv("AILDV_PYTHON", "/custom/python")
    assert verification._python_executable(tmp_path) == "/custom/python"


def test_missing_pytest_is_blocked_without_test_execution(tmp_path, monkeypatch):
    monkeypatch.setattr(verification, "_python_executable", lambda cwd: verification.sys.executable)
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=0, stdout="False\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = verification.execute_plan([_step(tmp_path)])
    assert result[0]["status"] == "blocked"
    assert "pytest" in result[0]["reason"]
    assert len(calls) == 1
    assert calls[0][1] == "-c"


def test_available_pytest_runs_with_selected_interpreter(tmp_path, monkeypatch):
    monkeypatch.setattr(verification, "_python_executable", lambda cwd: verification.sys.executable)
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(
            returncode=0,
            stdout="True\n" if argv[1] == "-c" else "2 passed",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = verification.execute_plan([_step(tmp_path)])
    assert result[0]["status"] == "passed"
    assert result[0]["interpreter"] == verification.sys.executable
    assert calls[-1][1:] == ["-m", "pytest", "-q"]


def test_missing_executable_is_blocked(tmp_path):
    step = {"name": "Unavailable tool", "argv": ["not-a-real-aildv-binary"],
            "cwd": str(tmp_path), "status": "planned"}
    result = verification.execute_plan([step])[0]
    assert result["status"] == "blocked"
    assert "Executable unavailable" in result["reason"]


def test_missing_module_at_runtime_is_blocked(tmp_path, monkeypatch):
    monkeypatch.setattr(verification, "_python_executable", lambda cwd: verification.sys.executable)
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        if argv[1] == "-c":
            return SimpleNamespace(returncode=0, stdout="True\n", stderr="")
        return SimpleNamespace(returncode=1, stdout="", stderr="No module named pytest")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = verification.execute_plan([_step(tmp_path)])[0]
    assert result["status"] == "blocked"
    assert result["exit_code"] == 1


def test_timed_out_run_is_not_success(tmp_path, monkeypatch):
    monkeypatch.setattr(verification, "_python_executable", lambda cwd: verification.sys.executable)

    def fake_run(argv, **kwargs):
        if argv[1] == "-c":
            return __import__("types").SimpleNamespace(returncode=0, stdout="True\n", stderr="")
        raise subprocess.TimeoutExpired(cmd=argv, timeout=kwargs.get("timeout", 1))

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = verification.execute_plan([_step(tmp_path)], timeout=1)[0]
    assert result["status"] == "timed-out"
    assert result["duration_seconds"] == 1
    assert "exit_code" not in result or result.get("exit_code") is None


def test_command_output_is_truncated(tmp_path, monkeypatch):
    monkeypatch.setattr(verification, "_python_executable", lambda cwd: verification.sys.executable)

    def fake_run(argv, **kwargs):
        if argv[1] == "-c":
            return __import__("types").SimpleNamespace(returncode=0, stdout="True\n", stderr="")
        return __import__("types").SimpleNamespace(returncode=1, stdout="x" * 7000, stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = verification.execute_plan([_step(tmp_path)])[0]
    assert result["status"] == "failed"
    assert len(result["output"]) <= 6000


def test_command_output_is_redacted(tmp_path, monkeypatch):
    """Completed checks must not return bearer tokens or cloud secrets in reports."""
    monkeypatch.setattr(verification, "_python_executable", lambda cwd: verification.sys.executable)

    def fake_run(argv, **kwargs):
        if argv[1] == "-c":
            return SimpleNamespace(returncode=0, stdout="True\n", stderr="")
        return SimpleNamespace(
            returncode=0,
            stdout="Authorization: Bearer local-short-lived\n",
            stderr="AWS_SECRET_ACCESS_KEY=not-for-logs",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = verification.execute_plan([_step(tmp_path)])[0]
    assert result["status"] == "passed"
    assert "local-short-lived" not in result["output"]
    assert "not-for-logs" not in result["output"]
    assert "[REDACTED]" in result["output"]


def _run_with_stdout(tmp_path, monkeypatch, stdout, returncode=0):
    monkeypatch.setattr(verification, "_python_executable", lambda cwd: verification.sys.executable)

    def fake_run(argv, **kwargs):
        if argv[1] == "-c":
            return SimpleNamespace(returncode=0, stdout="True\n", stderr="")
        return SimpleNamespace(returncode=returncode, stdout=stdout, stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    return verification.execute_plan([_step(tmp_path)])[0]


def test_pytest_summary_is_parsed(tmp_path, monkeypatch):
    result = _run_with_stdout(tmp_path, monkeypatch, "2 passed, 1 skipped in 0.10s\n")
    assert result["status"] == "passed"
    assert result["summary"]["runner"] == "pytest"
    assert result["summary"]["passed"] == 2
    assert result["summary"]["skipped"] == 1


def test_pytest_failure_summary_is_parsed(tmp_path, monkeypatch):
    result = _run_with_stdout(
        tmp_path, monkeypatch, "1 failed, 2 passed in 0.10s\n", returncode=1
    )
    assert result["status"] == "failed"
    assert result["summary"]["failed"] == 1
    assert result["summary"]["passed"] == 2


def test_unittest_summary_is_parsed(tmp_path, monkeypatch):
    step = {"name": "Python tests", "argv": ["python", "-m", "unittest", "discover"],
            "cwd": str(tmp_path), "status": "planned"}
    monkeypatch.setattr(verification, "_python_executable", lambda cwd: verification.sys.executable)

    def fake_run(argv, **kwargs):
        return SimpleNamespace(returncode=0, stdout="Ran 3 tests in 0.02s\n\nOK\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = verification.execute_plan([step])[0]
    assert result["summary"]["runner"] == "unittest"
    assert result["summary"]["passed"] == 3
    assert result["summary"]["detail"] == "OK"


def test_unknown_runner_has_no_summary(tmp_path, monkeypatch):
    step = {"name": "Custom", "argv": ["python", "custom_runner.py"],
            "cwd": str(tmp_path), "status": "planned"}
    monkeypatch.setattr(verification, "_python_executable", lambda cwd: verification.sys.executable)

    def fake_run(argv, **kwargs):
        return SimpleNamespace(returncode=0, stdout="everything is fine\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = verification.execute_plan([step])[0]
    assert result["summary"] is None


def test_summary_never_leaks_secrets(tmp_path, monkeypatch):
    result = _run_with_stdout(
        tmp_path, monkeypatch,
        "2 passed in 0.1s\nAuthorization: Bearer local-short-lived\n",
    )
    assert "local-short-lived" not in str(result["summary"])


def test_failed_step_reports_failure_kind(tmp_path, monkeypatch):
    result = _run_with_stdout(
        tmp_path, monkeypatch,
        "Connection refused to localhost:5432\n", returncode=1,
    )
    assert result["status"] == "failed"
    assert result["failure_kind"] == "infrastructure"


def test_passed_step_has_no_failure_kind(tmp_path, monkeypatch):
    result = _run_with_stdout(tmp_path, monkeypatch, "2 passed in 0.1s\n")
    assert result["status"] == "passed"
    assert "failure_kind" not in result
