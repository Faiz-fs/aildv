# Real-repository validation

Status: **INCOMPLETE — the v0.9.0 validation gate is NOT passed.**

The v0.9.0 gate requires validation against one real repository per supported
type. This environment has no such repositories available, so only the Python
case could be validated. Synthetic fixtures are not a substitute
("Real repositories over fixtures").

## Validated

### Python application — the AILDV repository itself (Windows, Python 3.13)

Command: `aildv inspect .`, `aildv verify .`, `aildv verify . --run`,
`aildv feature plan "..." .`, `aildv env .`

| Aspect | Result |
| --- | --- |
| Language detection | Python detected from `pyproject.toml` |
| Primary project | `.` (Python) — correct |
| Components | `tests` classified as tests; `.` as application |
| Test tooling | pytest detected from `pyproject.toml` |
| Verification plan | `python -m pytest -q` (category `local-unit`) |
| Execution | `passed`, exit 0, summary `135 passed, 2 skipped` (at time of run) |
| Feature plan | Relevant files matched by keyword; Unknowns section present |
| Env discovery | Interpreter + source reported; no values leaked |

What was missed / needed manual interpretation: nothing blocking. The
inspector's 20 000-file cap and the exclusion of `.venv`/`build`/`dist` mean a
truncated scan is possible on very large repositories (not hit here).

What was fixed as a result: nothing in this run; earlier milestones fixed the
CI classification and summary parsing found during development.

## Not validated (human action required)

For each type below, run the listed commands on a real repository and record
the result here. Until then the type stays **Experimental** in
`docs/SUPPORT_MATRIX.md`.

| Type | Repository to use | Commands to run |
| --- | --- | --- |
| Java / Spring | a real Maven or Gradle service | `aildv inspect .`, `aildv verify .`, `aildv verify . --run` |
| .NET | a real ASP.NET Core solution | `aildv inspect .`, `aildv verify .`, `aildv verify . --run` |
| Flutter | a real Flutter app | `aildv inspect .`, `aildv verify .`, `aildv verify . --run` |
| JS / TS | a real Node/React/Vite app | `aildv inspect .`, `aildv verify .`, `aildv verify . --run` |
| Docker-based | a real Compose project | `aildv services .`, `aildv db .` |
| API-driven | a real OpenAPI service | `aildv api .`, `aildv api . --base <old> --head <new>` |
| Multi-component | a real monorepo | `aildv inspect .`, `aildv feature plan "<request>" .` |

For each, record: what was detected, what was missed, what was fixed, and
whether the primary project and verification commands were correct.

## Coding-agent integrations

The v1.0.0 gate requires at least three coding-agent integrations validated end
to end. None have been validated in this environment. To validate one:

1. `aildv init <repo> --agents <agent>`.
2. Give the agent a feature request and have it use
   `aildv feature plan` / `aildv verify --run --json` / `aildv diagnose`.
3. Record whether the agent's work was correct and whether AILDV's evidence
   matched reality.

## How to mark the gate passed

Only after every row above has a recorded result on a real repository may the
v0.9.0/v1.0.0 validation gate be marked passed. A gate claimed without evidence
is a failure.
