# AILDV state at handover (baseline v0.1.0, M2 in progress)

Recorded by the incoming maintainer. Everything below was observed by running
the tool against this repository itself; nothing was fixed during this step.

## Repo at handover

- Baseline commit: `6089310 initial commit v0.1.0`
- Working tree carries uncommitted v0.2.0 development (M2): GitLab CI
  discovery (`src/aildv/ci_reader.py`), redaction (`src/aildv/redaction.py`),
  verification execution (`src/aildv/verification.py`), CLI wiring
  (`src/aildv/cli.py`), plus new tests under `tests/`.
- Python 3.13.17 on Windows 11; virtual env `.venv` with `ruff 0.17.5`,
  `pytest 9.2.0`, `PyYAML 6.0.3`.

## Baseline verification (observed)

- `ruff check .`: clean (all checks passed).
- `python -m pytest -q`: 97 passed, 1 skipped. (Handover notes said 101
  passing; the actual count in this tree is 97 passed, 1 skipped.)
- `aildv --version`: `AILDV 0.1.0` — `get_version()` reads installed package
  metadata, falls back to `0.1.0`.
- `aildv inspect .`: works. Detects Python/pyproject.toml, pytest, primary
  project `.`, project map, components. Scans 32 files here because `.venv`
  and other ignored directories are excluded. No writes, no network.
- `aildv verify .`: works as a side-effect-free preview. Reports one planned
  step: `Python tests: python -m pytest -q`, status `planned`.
- `aildv verify . --json`: emits `{"executed": false, "steps": [...]}` with the
  planned step (argv, cwd, status).
- `aildv init . --dry-run`: works; previews the six generated documents
  without writing.

## What exists (M2, partially done in the working tree)

- GitLab CI discovery reads `.gitlab-ci.yml`/`.yaml` (up to 512 KB), parses
  with PyYAML, never executes CI scripts, does not resolve `include`/`extends`
 /`parallel`/`trigger`, does not evaluate shell operators or environment
  variables.
- Literal local test-runner commands are discovered with provenance
  (file, job, stage), working directory (including a literal `cd`), and setup
  prerequisites recorded but not executed.
- Discovered steps carry `category: "local-unit"`, `run_policy:
  "explicit-opt-in"`.
- Jobs matching `docker-build`, `owasp`, `kodem`, `deploy`, `destroy`,
  `switch-traffic`, `track-deploy`, `upload-docs` are dropped silently unless
  placed in the default/test stage, in which case they appear as `unsupported`
  with reason "Deployment, lifecycle, or external scan job is not a local test
  command". The handover rule says every non-runnable job must get a human
  readable reason — that is not yet met for jobs outside the test stage.
- Unsupported/dynamic/inherited jobs surface as `unsupported` rather than
  executable; `verify --run` refuses them (verified by `test_rejected_ci_job_never_executes_in_cli`).
- Execution (`execute_plan`): preserves argv arrays, `shell=False`, timeouts,
  6 KiB output cap, redaction, interpreter selection (explicit config →
  `.venv`/`venv` → active env → `sys.executable`), pytest availability probe.
- Statuses implemented: `planned`, `unsupported`, `blocked`, `passed`,
  `failed`, `timed-out`. `approval-required` does not exist.
- A planned step never renders as passed.

## What does not exist yet

- `aildv feature plan "<request>" [--json]` (M3): no structured impact report
  with components, files, tests, config, API definitions, docs, contracts,
  verification commands, and an explicit Unknowns section.
- `aildv feature context "<request>"` (M3): no deterministic context bundle.
- Full CI job categorization: only `local-unit` is emitted; `integration`,
  `api`, `smoke`, `performance`, `external-scan`, `deployment`, `setup`,
  `unknown` are missing.
- Docker Compose, Newman, JMeter, and API (OpenAPI/Postman) jobs are detected
  as evidence by the inspector but not classified as CI jobs.
- Local environment discovery beyond interpreter selection (M4): no framework
  test-runner detection beyond pytest probing, no required-services or
  env-var discovery, no blocked-vs-failed distinction for missing dependencies.
- `docs/` directory does not exist; no milestone acceptance criteria, no
  architecture/CLI/safety/support-matrix docs.

## Safety boundaries observed

- Execution is explicit opt-in (`--run`), uses argument arrays with
  `shell=False`, applies timeouts and output limits, and redacts secrets before
  display/storage. No deployment, destroy, traffic-switching, external-scan, or
  remote-database jobs are run.
