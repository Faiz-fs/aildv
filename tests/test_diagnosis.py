"""Failure diagnosis and recovery regression checks (v0.6.0)."""

import json

from aildv.cli import main
from aildv.diagnosis import (
    analyze_failure,
    classify_failure,
    detect_retry_loop,
    diagnose_results,
    recovery_plan,
)

PYTEST_FAILURE = """\
=========================== short test summary info ===========================
FAILED tests/test_orders.py::test_create_order - AssertionError: expected 200
FAILED tests/test_orders.py::test_list_orders
1 failed, 1 passed in 0.12s
"""


def test_analyze_pytest_failure():
    analysis = analyze_failure(PYTEST_FAILURE, ["python", "-m", "pytest", "-q"])
    assert analysis["kind"] == "integration"
    assert "tests/test_orders.py::test_create_order" in analysis["failing_tests"]
    assert "tests/test_orders.py" in analysis["files"]
    assert analysis["cause"].startswith("AssertionError")


def test_classify_kinds():
    assert classify_failure("Connection refused") == "infrastructure"
    assert classify_failure("ModuleNotFoundError: No module named 'x'") == "environment"
    assert classify_failure("SyntaxError: invalid syntax") == "build"
    assert classify_failure("unexpected status code 404") == "api"
    assert classify_failure("AssertionError: expected 200") == "integration"
    assert classify_failure("plain failure text") == "test"
    assert classify_failure("") == "unknown"


def test_groups_by_component():
    output = (
        "FAILED tests/unit/test_a.py::test_one\n"
        "FAILED tests/integration/test_b.py::test_two\n"
    )
    analysis = analyze_failure(output)
    assert set(analysis["groups"]) == {"tests/unit", "tests/integration"}


def test_recovery_plan_targets_file_then_full():
    analysis = analyze_failure(PYTEST_FAILURE, ["python", "-m", "pytest", "-q"])
    plan = recovery_plan(analysis, ["python", "-m", "pytest", "-q"])
    assert plan["targeted"] == [["python", "-m", "pytest", "-q", "tests/test_orders.py"]]
    assert plan["full"] == ["python", "-m", "pytest", "-q"]
    assert "never rewrites" in plan["note"]


def test_retry_loop_detection():
    assert detect_retry_loop(["a", "a"]) is True
    assert detect_retry_loop(["a", "b"]) is False


def test_diagnose_results_groups_and_flags_retry_loop():
    payload = {
        "executed": True,
        "steps": [
            {"name": "Python tests", "argv": ["python", "-m", "pytest", "-q"],
             "cwd": ".", "status": "failed", "output": PYTEST_FAILURE},
            {"name": "Python tests 2", "argv": ["python", "-m", "pytest", "-q"],
             "cwd": ".", "status": "failed", "output": PYTEST_FAILURE},
            {"name": "Go tests", "argv": ["go", "test", "./..."],
             "cwd": ".", "status": "passed", "output": "ok"},
        ],
    }
    report = diagnose_results(payload)
    assert len(report["failures"]) == 2
    assert report["retry_loop_detected"] is True
    assert "tests" in report["grouped_by_component"]
    assert report["evidence_preserved"] is True


def test_cli_diagnose_json_and_exit_code(tmp_path, capsys):
    payload = {
        "executed": True,
        "steps": [{
            "name": "Python tests", "argv": ["python", "-m", "pytest", "-q"],
            "cwd": ".", "status": "failed", "output": PYTEST_FAILURE,
        }],
    }
    results = tmp_path / "results.json"
    results.write_text(json.dumps(payload), encoding="utf-8")
    assert main(["diagnose", str(results), "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["failures"][0]["kind"] == "integration"


def test_cli_diagnose_clean_results_exit_zero(tmp_path, capsys):
    payload = {"executed": True, "steps": [
        {"name": "Python tests", "argv": ["python", "-m", "pytest", "-q"],
         "cwd": ".", "status": "passed", "output": "2 passed"},
    ]}
    results = tmp_path / "results.json"
    results.write_text(json.dumps(payload), encoding="utf-8")
    assert main(["diagnose", str(results)]) == 0
    assert "No failed steps" in capsys.readouterr().out