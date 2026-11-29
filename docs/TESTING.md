# Testing

## Layout

```
tests/
  test_inspector.py            # inspection and matched-file evidence
  test_project_reader.py       # manifest readers
  test_config_reader.py        # package.json reader
  test_component_classifier.py # component/project classification
  test_workflows.py            # end-to-end CLI and cross-language cases
  test_ci_reader.py            # GitLab CI discovery (original M2 tests)
  test_ci_categories.py        # CI job categorization (v0.2.0)
  test_verification.py         # interpreter selection, blocked runners, summaries
  test_redaction.py            # secret redaction
  test_feature.py              # feature impact analysis (v0.2.0 M3)
  test_environment.py          # local toolchain discovery (M4)
  test_orchestration.py        # Compose services (v0.3.0)
  test_api_db.py               # OpenAPI/DB/contract diff (v0.4.0)
  test_agents.py               # agent integration (v0.5.0)
  test_diagnosis.py            # failure diagnosis (v0.6.0)
  test_traceability.py         # traceability/history (v0.7.0)
  test_reliability.py          # adapters/cache/results (v0.8.0)
  test_hardening.py            # compatibility, secrets, network, generated files
  ci-fixtures/
    salary-shape/.gitlab-ci.yml  # sanitized real-shape CI fixture
```

## Running

```powershell
python -m ruff check .
python -m pytest -q
```

Both must be green. Declared Python versions are 3.11–3.13
(`.github/workflows/ci.yml`); run the matrix in CI.

## Conventions

- Use `tmp_path` to build synthetic repositories; never write into the repo.
- Helper `put(root, relative, content)` creates a file and its parents.
- Prefer asserting the public contract (statuses, categories, JSON keys) over
  internal helpers.
- Mock the environment, not the logic: `monkeypatch` `shutil.which`,
  `subprocess.run`, and `_python_executable` so tests are deterministic across
  machines.
- A behavior change or a bug fix must add or update a regression test.

## Real-shape CI fixtures

Put sanitized CI files under `tests/ci-fixtures/<name>/` — no secrets, no real
hostnames. `discover_gitlab_checks` reads only the CI file, so other fixture
files are harmless, but a `cd` target must exist as a real directory (add a
placeholder file such as `.keep`).

Assert: every job is classified exactly once, non-runnable jobs carry a reason,
working directories resolve, and quoting is handled.

## Windows / POSIX considerations

- `cd app\sub` resolves on Windows but not POSIX (backslash is a literal
  filename character there). Guard such tests with
  `@pytest.mark.skipif(sys.platform != "win32", ...)`.
- Use `os.path`/`pathlib` for paths; never hardcode a separator in an assertion.
- Interpreter paths differ (`Scripts/python.exe` vs `bin/python`); derive them
  from `sys.platform`.
- Fixtures must be written with `encoding="utf-8"` and read the same way.

## Adding a test for a new adapter

See `docs/EXTENDING.md` — cover the happy path, a malformed input, a
dangerous/non-local command, and that the registry is actually used.
