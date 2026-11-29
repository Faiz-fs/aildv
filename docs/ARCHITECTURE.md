# Architecture

AILDV is a read-only-first CLI. Every command inspects the repository, derives
a plan, and — only with explicit opt-in — executes local commands. It never
rewrites application code and never reaches a remote host.

## Module responsibilities

| Module | Responsibility |
| --- | --- |
| `cli.py` | Argument parsing, command dispatch, text/JSON rendering, exit codes |
| `inspector.py` | Bounded, read-only file walk; detects languages, build tools, infrastructure, test tooling, source files |
| `component_classifier.py` | Groups matched files into components; finds the primary project and project boundaries |
| `project_reader.py` | Reads Go/Java/.NET/Python/Flutter manifests |
| `config_reader.py` | Reads `package.json` (frameworks, test tools, scripts, package manager) |
| `ci_reader.py` | Parses GitLab CI, classifies every job, discovers local test commands |
| `verification.py` | Builds the verification plan, executes `planned` steps, parses summaries |
| `adapters.py` | Extension points: framework detectors, CI providers, verification adapters |
| `feature.py` | Deterministic feature impact analysis (plan + context bundle) |
| `environment.py` | Local toolchain discovery (interpreter, frameworks, services, env-var names) |
| `orchestration.py` | Compose service graph, running-state, approved start/stop |
| `api_db.py` | OpenAPI discovery, contract diff, database and migration detection |
| `diagnosis.py` | Failure classification, analysis, recovery planning, retry-loop detection |
| `traceability.py` | Requirement→file→evidence chain, completion report, local history |
| `redaction.py` | Secret redaction for all diagnostics and stored output |
| `results.py` | Structured-result envelope (`schema_version`, `command`) |
| `cache.py` | Opt-in, signature-invalidated local cache |
| `onboarding.py` | Generates `AGENTS.md`, `ai/*`, and optional per-agent pointers |

## Data flow

```
inspect  ->  classify  ->  plan  ->  verify  ->  report
```

1. **inspect** (`inspector`) walks the repository (bounded, symlink-aware,
   generated/vendor dirs excluded) and records matched files per label.
2. **classify** (`component_classifier`, `project_reader`, `config_reader`)
   turns matched files into components, a primary project, and project
   boundaries.
3. **plan** (`verification_plan` → `adapters.plan_verification`, `ci_reader`)
   produces the ordered list of steps, each with a status.
4. **verify** (`execute_plan`) runs only `planned` steps and attaches exit
   code, duration, capped/redacted output, a parsed summary, and a
   `failure_kind` on failure.
5. **report** (`diagnosis`, `traceability`, `feature`) turns results into
   diagnoses, traceability, and completion reports.

## Key data structures

**Step** (the unit of a verification plan):

```json
{
  "name": "GitLab CI: unit-tests",
  "argv": ["python", "-m", "pytest", "-q"],
  "cwd": "E:/repo/app",
  "status": "planned",
  "category": "local-unit",
  "source": {"file": ".gitlab-ci.yml", "job": "unit-tests", "stage": "test"},
  "provenance": "gitlab-ci",
  "run_policy": "explicit-opt-in",
  "prerequisites": ["pip install -r requirements.txt"]
}
```

**Result** (a step after execution) adds `exit_code`, `duration_seconds`,
`output`, `summary`, and — on failure — `failure_kind`.

**Statuses**: `planned`, `blocked`, `approval-required`, `unsupported`,
`passed`, `failed`, `timed-out` (services add `started`, `stopped`,
`service-startup-failed`, `service-stop-failed`).

**Categories**: `local-unit`, `integration`, `api`, `smoke`, `performance`,
`external-scan`, `deployment`, `setup`, `unknown`.

## Invariants that must never break

1. A `planned` step is never rendered as `passed` before it is executed.
2. Only a real zero exit code yields `passed`.
3. Execution is opt-in (`--run`); `approval-required` steps never run.
4. Setup/prerequisite statements are never executed automatically.
5. Every CI job produces exactly one plan entry with a reason when not runnable.
6. No network access, no LLM calls, no non-`127.0.0.1` connections.
7. Secrets are redacted before display or storage; env-var **values** are never
   read.
8. Existing CLI commands, flags, JSON keys, and exit codes are preserved;
   changes are additive.
9. An interrupted run never produces a success result.
