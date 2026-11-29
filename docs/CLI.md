# CLI reference (the output contract)

Every command accepts an optional repository `path` (default `.`). JSON output
is available with `--json` where noted. Machine-readable results carry
`schema_version` and `command` (see `results.py`).

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success (including a verification plan that was not executed) |
| 1 | A run reported failure: `verify --run` had a `failed`/`timed-out` step; `api --base/--head` found breaking changes; `services` had a `service-startup-failed`; `diagnose` found failures |
| 2 | Usage error (unknown command, missing path, bad `--timeout`) or `services --start/--stop` without `--approve` |

## Commands

### `aildv inspect [path] [--json] [--cache]`

Read-only repository inspection: languages, build tools, infrastructure, test
tooling, detected projects, components, project map, primary project.
`--cache` reuses a signature-validated local cache (`.aildv/cache.json`).

### `aildv init [path] [--dry-run] [--force] [--agents LIST]`

Generates `AGENTS.md`, `ai/workflow.md`, `ai/repository.md`,
`ai/test-matrix.md`, `ai/qa-test-guide.md`, `ai/report-template.md`,
`ai/handoff.md`. Never overwrites an existing file unless `--force`.
`--agents claude,gemini,codex,cursor,antigravity` adds thin pointer files.

### `aildv verify [path] [--json] [--run] [--timeout N] [--output FILE] [--history]`

Plans local checks. `--run` executes only `planned` steps (argv arrays,
`shell=False`, per-step timeout 1–3600s, 6 KiB output cap, redaction).
`--output` writes the JSON payload to a file; `--history` appends a redacted
record to `.aildv/history.json`.

JSON: `{schema_version, command, executed, steps[]}`.

### `aildv env [path] [--json]`

Read-only toolchain discovery: interpreter + source, test frameworks,
manifests, Docker/Compose services, environment-variable **names only**,
`blocked` items, and setup recommendations. Never installs anything.

### `aildv services [path] [--json] [--start|--stop] [--approve] [--timeout N]`

Compose service graph, published ports/URLs, running state, start/stop plans.
`--start`/`--stop` require `--approve`; a service already listening is never
started again; unhealthy services are `service-startup-failed`.

### `aildv api [path] [--json] [--request TEXT] [--base FILE --head FILE]`

Discovers OpenAPI definitions and endpoints, matches `--request` to affected
endpoints, lists Newman collections. `--base`/`--head` diff two OpenAPI
documents (exit 1 when breaking changes exist).

### `aildv db [path] [--json]`

Database technology, migration tooling, and local database services. Only
`127.0.0.1` is probed; remote/production databases are never contacted.

### `aildv feature plan "<request>" [path] [--json]`

Deterministic impact report: likely components, source files, tests, config,
API definitions, docs, contracts to preserve, verification commands, and an
explicit `unknowns` section. No network, no LLM, no invented requirements.

### `aildv feature context "<request>" [path] [--json]`

Compact context bundle (`read_first` capped at 25 paths) for an agent.

### `aildv trace "<request>" [path] [--json] [--results FILE] [--claims FILE]`

Requirement → files → evidence chain with doc-impact suggestions and a
completion report that separates observed evidence from agent claims.

### `aildv diagnose <results.json> [--json]`

Parses a saved `verify --output` file into failure kind, cause, failing tests,
files, per-component groups, a targeted-then-full recovery plan, and retry-loop
detection. Executes nothing.

### `aildv history [path] [--json]`

Lists local run history recorded by `verify --run --history`.

### `aildv --version` / `--verbose`

`--version` prints `AILDV <version>`. `--verbose` logs progress to stderr
(stdout stays machine-readable).

## JSON output schemas

**verify** (`--json`):

```json
{
  "schema_version": 1,
  "command": "verify",
  "executed": false,
  "steps": [
    {"name": "...", "argv": ["..."], "cwd": "...", "status": "planned",
     "category": "local-unit", "prerequisites": [], "reason": null}
  ]
}
```

After `--run`, each executed step additionally has `exit_code`,
`duration_seconds`, `output`, `summary` (or `null`), and, on failure,
`failure_kind`.

**inspect** (`--json`): `path`, `languages`, `build_tools`, `infrastructure`,
`test_tools`, `matched_files`, `files_scanned`, `truncated`, `classification`
(`primary_project`, `components`, `project_map`), plus `projects` and
`project_config` when detected.

**feature plan** (`--json`): `request`, `repository`, `likely_components`,
`relevant_source_files`, `tests`, `config`, `api_definitions`, `docs`,
`contracts_to_preserve`, `verification_commands`, `unknowns`.

**diagnose** (`--json`): `failures[]` (each with `kind`, `cause`,
`failing_tests`, `files`, `groups`, `signature`, `recovery`),
`grouped_by_component`, `retry_loop_detected`, `evidence_preserved`, `note`.

## Compatibility policy

New fields may be added within a schema version. Existing fields are never
renamed or removed; a breaking change requires a documented decision and human
approval (see `docs/DECISIONS.md`).
