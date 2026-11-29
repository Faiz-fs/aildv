"""CI job classification regression checks (v0.2.0, M2).

Every job in a repository's GitLab CI file must be classified: none are
silently dropped, and every non-runnable job carries a human-readable reason.
"""

import json
import sys

import pytest

from aildv.ci_reader import discover_gitlab_checks
from aildv.verification import execute_plan

FIXTURE_ROOT = __import__("pathlib").Path(__file__).parent / "ci-fixtures" / "salary-shape"

ALL_CATEGORIES = {
    "local-unit",
    "integration",
    "api",
    "smoke",
    "performance",
    "external-scan",
    "deployment",
    "setup",
    "unknown",
}


def _ci(tmp_path, content):
    (tmp_path / ".gitlab-ci.yml").write_text(content, encoding="utf-8")


def _job(checks, name):
    return next(check for check in checks if check.get("source", {}).get("job") == name)


def test_every_fixture_job_is_classified_once():
    checks = discover_gitlab_checks(FIXTURE_ROOT)
    names = {check["source"]["job"] for check in checks}
    assert names == {
        "prepare-environment",
        "unit-tests",
        "integration-tests",
        "api-tests",
        "smoke-tests",
        "performance-tests",
        "security-scan",
        "release",
        "undocumented-job",
    }
    assert len(checks) == len(names)
    for check in checks:
        assert check["category"] in ALL_CATEGORIES
        assert check["provenance"] == "gitlab-ci"
        assert check["source"]["file"] == ".gitlab-ci.yml"
        # Every non-plannable job must explain why.
        if check["status"] != "planned":
            assert check["status"] in {"unsupported", "blocked", "approval-required"}
            assert check["reason"]


def test_fixture_covers_all_categories():
    checks = discover_gitlab_checks(FIXTURE_ROOT)
    categories = {check["category"] for check in checks}
    assert categories == ALL_CATEGORIES


def test_fixture_unit_tests_planned_local_unit():
    checks = discover_gitlab_checks(FIXTURE_ROOT)
    check = _job(checks, "unit-tests")
    assert check["status"] == "planned"
    assert check["category"] == "local-unit"
    assert check["cwd"] == str(FIXTURE_ROOT / "app")
    assert check["argv"][-2:] == ["-p", "test_*.py"]
    assert check["prerequisites"] == []


def test_fixture_docker_compose_integration_not_auto_run(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda cmd: "/fake/bin/" + cmd)
    checks = discover_gitlab_checks(FIXTURE_ROOT)
    check = _job(checks, "integration-tests")
    assert check["category"] == "integration"
    assert check["status"] == "approval-required"
    assert "docker" in check["reason"].lower()
    assert execute_plan([check])[0]["status"] == "approval-required"


def test_fixture_newman_api_not_auto_run(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda cmd: "/fake/bin/" + cmd)
    checks = discover_gitlab_checks(FIXTURE_ROOT)
    check = _job(checks, "api-tests")
    assert check["category"] == "api"
    assert check["status"] == "approval-required"
    assert "newman" in check["reason"].lower()
    assert execute_plan([check])[0]["status"] == "approval-required"


def test_fixture_jmeter_performance_not_auto_run(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda cmd: "/fake/bin/" + cmd)
    checks = discover_gitlab_checks(FIXTURE_ROOT)
    check = _job(checks, "performance-tests")
    assert check["category"] == "performance"
    assert check["status"] == "approval-required"
    assert "jmeter" in check["reason"].lower()


def test_fixture_smoke_tests_planned(tmp_path, monkeypatch):
    checks = discover_gitlab_checks(FIXTURE_ROOT)
    check = _job(checks, "smoke-tests")
    assert check["category"] == "smoke"
    assert check["status"] == "planned"
    assert check["argv"][:2] in (["python", "-m"], ["python3", "-m"])


def test_fixture_security_scan_is_external_scan(tmp_path):
    checks = discover_gitlab_checks(FIXTURE_ROOT)
    check = _job(checks, "security-scan")
    assert check["category"] == "external-scan"
    assert check["status"] == "unsupported"
    assert check["reason"]


def test_fixture_release_is_unsupported_deployment(tmp_path):
    checks = discover_gitlab_checks(FIXTURE_ROOT)
    check = _job(checks, "release")
    assert check["category"] == "deployment"
    assert check["status"] == "unsupported"
    assert "terraform" in check["reason"]
    assert execute_plan([check])[0]["status"] == "unsupported"


def test_fixture_setup_job_is_not_executed(tmp_path):
    checks = discover_gitlab_checks(FIXTURE_ROOT)
    check = _job(checks, "prepare-environment")
    assert check["category"] == "setup"
    assert check["status"] == "unsupported"
    assert check["prerequisites"] == ["python -m pip install -r requirements.txt"]


def test_fixture_unknown_job_has_reason(tmp_path):
    checks = discover_gitlab_checks(FIXTURE_ROOT)
    check = _job(checks, "undocumented-job")
    assert check["category"] == "unknown"
    assert check["status"] == "unsupported"
    assert check["reason"] == "No supported local test command was found in this job"


def test_dangerous_job_outside_test_stage_is_never_silent(tmp_path):
    _ci(tmp_path, 'deploy:\n  stage: release\n  script:\n    - terraform apply -auto-approve\n')
    checks = discover_gitlab_checks(tmp_path)
    assert len(checks) == 1
    assert checks[0]["status"] == "unsupported"
    assert checks[0]["category"] == "deployment"
    assert checks[0]["reason"]
    assert execute_plan(checks)[0]["status"] == "unsupported"


def test_missing_docker_executable_is_blocked(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda cmd: None)
    _ci(tmp_path, 'unit:\n  script:\n    - docker-compose up -d\n')
    checks = discover_gitlab_checks(tmp_path)
    assert len(checks) == 1
    assert checks[0]["status"] == "blocked"
    assert "Executable unavailable" in checks[0]["reason"]


def test_multiline_ci_script_is_not_turned_into_argv(tmp_path):
    """A multi-line shell script must never become a runnable argv or leak text."""
    _ci(tmp_path, (
        "build-service:\n"
        "  stage: build\n"
        "  script:\n"
        "    - |\n"
        "      docker build --build-arg CI_JOB_TOKEN=${CI_JOB_TOKEN} .\n"
        "      docker push $IMAGE_TAG\n"
        "      if [ $CI_COMMIT_BRANCH = master ]; then docker tag a b; fi\n"
    ))
    checks = discover_gitlab_checks(tmp_path)
    assert len(checks) == 1
    step = checks[0]
    assert step["status"] == "unsupported"
    assert step["argv"] == ["docker"]
    assert "Multi-line" in step["reason"]
    # Nothing from the script body may appear anywhere in the step.
    rendered = json.dumps(step)
    for leaked in ("CI_JOB_TOKEN", "IMAGE_TAG", "docker push", "docker build"):
        assert leaked not in rendered


def test_variable_expansion_never_becomes_a_command(tmp_path):
    _ci(tmp_path, 'unit:\n  script:\n    - newman run $COLLECTION_PATH\n')
    step = discover_gitlab_checks(tmp_path)[0]
    assert step["status"] == "unsupported"
    assert step["argv"] == ["newman"]
    assert "COLLECTION_PATH" not in json.dumps(step)


def test_quoted_cd_path_resolves(tmp_path):
    (tmp_path / "app").mkdir()
    _ci(tmp_path, 'unit:\n  script:\n    - cd "app"\n    - python -m pytest -q\n')
    checks = discover_gitlab_checks(tmp_path)
    assert len(checks) == 1
    assert checks[0]["status"] == "planned"
    assert checks[0]["category"] == "local-unit"
    assert checks[0]["cwd"] == str(tmp_path / "app")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows path semantics")
def test_backslash_cd_resolves_on_windows(tmp_path):
    (tmp_path / "app" / "sub").mkdir(parents=True)
    _ci(tmp_path, 'unit:\n  script:\n    - cd app\\sub\n    - python -m pytest -q\n')
    checks = discover_gitlab_checks(tmp_path)
    assert len(checks) == 1
    assert checks[0]["status"] == "planned"
    assert checks[0]["cwd"] == str(tmp_path / "app" / "sub")


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX path semantics")
def test_backslash_cd_does_not_resolve_on_posix(tmp_path):
    _ci(tmp_path, 'unit:\n  script:\n    - cd app\\sub\n    - python -m pytest -q\n')
    checks = discover_gitlab_checks(tmp_path)
    assert not any(check["status"] == "planned" for check in checks)


def test_local_discovered_steps_carry_local_unit_category(tmp_path):
    (tmp_path / "go.mod").write_text("module example\n", encoding="utf-8")
    (tmp_path / "handler_test.go").write_text("package main\n", encoding="utf-8")
    from aildv.inspector import inspect_repository
    from aildv.verification import verification_plan

    info = inspect_repository(tmp_path)
    steps = verification_plan(tmp_path, info, [])
    assert steps
    for step in steps:
        if step["status"] == "planned":
            assert step.get("category") == "local-unit"
