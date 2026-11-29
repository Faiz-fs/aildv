"""GitLab CI discovery regression checks."""

from aildv.ci_reader import discover_gitlab_checks
from aildv.inspector import inspect_repository
from aildv.verification import execute_plan, verification_plan


def _ci(tmp_path, content):
    (tmp_path / ".gitlab-ci.yml").write_text(content, encoding="utf-8")


def test_salary_shape_cwd_and_provenance(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "requirements.txt").write_text("flask\n")
    _ci(tmp_path, '''unit:
  stage: test
  before_script:
    - cd app
  script:
    - python -m coverage run --omit="tests/*" -m unittest discover -s tests -p "test_*.py"
''')
    checks = discover_gitlab_checks(tmp_path)
    assert len(checks) == 1
    assert checks[0]["argv"][-2:] == ["-p", "test_*.py"]
    assert checks[0]["cwd"] == str(tmp_path / "app")
    assert checks[0]["source"]["job"] == "unit"
    plan = verification_plan(tmp_path, inspect_repository(tmp_path), [])
    assert any(x.get("source", {}).get("job") == "unit" for x in plan)


def test_dangerous_job_never_runs(tmp_path):
    _ci(tmp_path, 'deploy:\n  script:\n    - terraform apply -auto-approve\n')
    checks = discover_gitlab_checks(tmp_path)
    assert len(checks) == 1 and checks[0]["status"] == "unsupported"
    assert execute_plan(checks)[0]["status"] == "unsupported"


def test_shell_operators_are_not_executable(tmp_path):
    _ci(tmp_path, 'test:\n  script:\n    - python -m pytest -q && rm -rf .git\n')
    checks = discover_gitlab_checks(tmp_path)
    assert len(checks) == 1 and checks[0]["status"] == "unsupported"


def test_yaml_include_not_silently_ignored(tmp_path):
    _ci(tmp_path, 'include:\n  - local: other.yml\n')
    assert discover_gitlab_checks(tmp_path)[0]["status"] == "unsupported"


def test_sibling_cd_cannot_escape_repo(tmp_path):
    _ci(tmp_path, 'unit:\n  script:\n    - cd ../outside\n    - python -m pytest -q\n')
    assert not any(x["status"] == "planned" for x in discover_gitlab_checks(tmp_path))


def test_unittest_direct_command(tmp_path):
    _ci(tmp_path, 'unit:\n  script:\n    - python -m unittest discover -s tests\n')
    assert discover_gitlab_checks(tmp_path)[0]["argv"][1:3] == ["-m", "unittest"]


def test_ci_setup_is_recorded_not_executed(tmp_path):
    (tmp_path / "app").mkdir()
    _ci(tmp_path, '''unit:
  before_script:
    - pip install -r requirements.txt
    - cd app
  script:
    - python -m unittest discover -s tests
''')
    check = discover_gitlab_checks(tmp_path)[0]
    assert check["prerequisites"] == ["pip install -r requirements.txt"]
    assert check["cwd"] == str(tmp_path / "app")
    assert check["status"] == "planned"


def test_ci_json_preview_and_source(tmp_path, capsys):
    import json

    from aildv.cli import main

    (tmp_path / "app").mkdir()
    _ci(tmp_path, '''unit:
  script:
    - cd app
    - python -m unittest discover -s tests
''')
    assert main(["verify", str(tmp_path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["executed"] is False
    assert any(s.get("source", {}).get("job") == "unit" for s in payload["steps"])


def test_rejected_ci_job_never_executes_in_cli(tmp_path, monkeypatch, capsys):
    from aildv.cli import main

    _ci(tmp_path, 'deploy:\n  script:\n    - terraform apply -auto-approve\n')
    assert main(["verify", str(tmp_path), "--run"]) == 0
    output = capsys.readouterr().out
    assert "unsupported" in output
    assert "terraform apply" not in output


def test_unsafe_shell_chaining_is_not_runnable(tmp_path):
    _ci(tmp_path, 'unit:\n  script:\n    - python -m unittest && echo done\n')
    checks = discover_gitlab_checks(tmp_path)
    assert checks[0]["status"] == "unsupported"
    assert execute_plan(checks)[0]["status"] == "unsupported"
