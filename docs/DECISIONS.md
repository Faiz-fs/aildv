# Decisions (ADR-style)

Short log of non-obvious choices and why. Newest first.

## ADR-007 — Local-only database probes; contract diff is explicit

`aildv db` and `aildv services` only ever connect to `127.0.0.1`. AILDV has no
code path that reaches a remote host, so it cannot touch a production database
even by accident. Contract diffing takes two explicit file paths
(`--base`/`--head`) rather than fetching a baseline from git or a registry, so
the comparison is deterministic and offline. A failed verification step is
tagged with a `failure_kind` so an unreachable service is never reported as a
test failure.

## ADR-006 — Service start/stop needs explicit approval and never duplicates

`aildv services` is read-only by default. `--start`/`--stop` require
`--approve`; without it AILDV refuses (exit 2) and runs nothing. A service
whose published local port is already accepting connections is reported as
running and is never started again. Start/stop use argument arrays with
`shell=False` and a timeout, and a service that fails to become healthy is
reported as `service-startup-failed` so it is never confused with a test
failure. AILDV still never deploys, destroys, or switches traffic.

## ADR-005 — Version bump policy

Milestones bump the package version when their scope is complete (`0.2.0`
after M2–M5). The jump to `1.0.0`, the git tag, and any publish are gated on
the v1.0.0 release gate (roadmap section 7) and require explicit human
approval. `get_version()` reads installed package metadata and the CLI
fallback constant is kept in sync with `pyproject.toml`.

## ADR-004 — Test summaries are parsed, never invented

`verify --run` attaches a `summary` only when the runner's own output reports
counts (pytest, unittest, go, dotnet, flutter). Unknown runners yield
`summary: null`. Summaries are parsed from the already-redacted output so a
summary can never leak a secret that the raw output redaction removed.

## ADR-003 — Environment discovery reports names, never values

`aildv env` reads environment-variable *names* from Compose `environment`
blocks and GitLab CI `variables` (keys only) and never reads or prints values.
Missing dependencies are `blocked` with a setup recommendation, never
`failed`, and AILDV never installs anything or starts a service.

## ADR-002 — Feature analysis is deterministic heuristics, no LLM

`aildv feature plan/context` uses path/keyword/manifest matching over
already-inspected metadata. No network access, no LLM calls, and no invented
requirements: anything not determinable from repository evidence is listed
under `unknowns`. Repeated runs on the same input are byte-identical.

## ADR-001 — CI jobs are classified, never silently dropped

Every job-like entry in `.gitlab-ci.yml` produces exactly one plan entry with
a `category` and, when not runnable, a human-readable `reason`. Jobs that
reach Docker, an external API, AWS, or similar are `approval-required` (or
`blocked` when the executable is missing) and are never auto-run, even with
`--run`. This trades a little verbosity for the safety guarantee that no
dangerous job can disappear from the plan.
