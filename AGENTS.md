# AGENTS.md — working on AILDV

Concise, tool-neutral guidance for any coding agent (or human) working in this
repository. Detailed docs live in `docs/`; this file is the entry point.

## What AILDV is

A local-first, agent-agnostic CLI that helps a coding agent **understand** a
repository, **plan** a feature, **verify** it locally, **diagnose** failures,
**update docs**, and produce **evidence**.

## What AILDV is not

- Not a coding agent. It never rewrites application code.
- Not a CI replacement, deployment tool, or broad security scanner.
- It never runs deployment, destroy, traffic-switching, external-scan, or
  remote/production-database jobs.

## Setup

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

macOS/Linux: `python3 -m venv .venv` and `source .venv/bin/activate`.

## Lint and test

```powershell
python -m ruff check .
python -m pytest -q
```

Both must be green before a change lands. Declared Python versions: 3.11–3.13
(see `.github/workflows/ci.yml`).

## Ground rules

1. Inspect before changing. Read the real code; do not guess at causes.
2. One focused change at a time. No large rewrites.
3. Preserve existing CLI commands, flags, JSON output shapes, and exit codes.
   New fields may be added; existing ones may not be renamed or removed.
4. Test after each change. Never leave the suite red between steps.
5. Evidence over claims. A planned command is never reported as passed; an
   agent's claim is not verification evidence.
6. Safety boundaries: execution is explicit opt-in (`--run`), uses argument
   arrays with `shell=False`, applies timeouts and output limits, and redacts
   secrets before display or storage.
7. Support only what is implemented and tested.
8. Docs ship with code — update docs in the same change as the behavior.
9. Never write secrets, tokens, or environment-variable values into code,
   tests, reports, or docs. Names only.

## Where things live

| Path | Contents |
| --- | --- |
| `src/aildv/cli.py` | Argument parsing and command dispatch |
| `src/aildv/inspector.py` | Read-only repository inspection |
| `src/aildv/component_classifier.py` | Component/project classification |
| `src/aildv/project_reader.py`, `config_reader.py` | Manifest/config readers |
| `src/aildv/ci_reader.py` | GitLab CI job discovery and classification |
| `src/aildv/verification.py` | Verification plan and execution |
| `src/aildv/adapters.py` | Extension points (framework/CI/verification) |
| `src/aildv/feature.py` | Deterministic feature impact analysis |
| `src/aildv/environment.py` | Local toolchain discovery |
| `src/aildv/orchestration.py` | Compose service discovery and start/stop |
| `src/aildv/api_db.py` | OpenAPI, contract diff, database discovery |
| `src/aildv/diagnosis.py` | Failure classification and recovery |
| `src/aildv/traceability.py` | Traceability, completion report, history |
| `src/aildv/redaction.py` | Secret redaction |
| `tests/` | Regression tests and real-shape CI fixtures |
| `docs/` | Detailed documentation (see below) |

## Do not

- Do not commit secrets, real hostnames, or customer data.
- Do not add a network call, an LLM call, or a non-`127.0.0.1` connection.
- Do not make a step `passed` without a real process exit code.
- Do not run setup/install commands automatically.
- Do not weaken a safety check to make a test pass.

## Docs

- `docs/ARCHITECTURE.md` — modules, data flow, invariants
- `docs/CLI.md` — commands, flags, exit codes, JSON schema
- `docs/CONFIGURATION.md` — config schema and compatibility
- `docs/SAFETY.md` — execution boundaries, approvals, redaction
- `docs/SUPPORT_MATRIX.md` — what is supported and at what confidence
- `docs/EXTENDING.md` — how to add an adapter
- `docs/TESTING.md` — test layout and fixtures
- `docs/WORKFLOWS.md`, `docs/TROUBLESHOOTING.md`, `docs/LIMITATIONS.md`
- `docs/VALIDATION.md`, `docs/BENCHMARKS.md` — evidence
- `docs/DECISIONS.md` — why non-obvious choices were made
- `docs/CONTRIBUTING_WITH_AI.md` — optional AI tooling
