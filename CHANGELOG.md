# Changelog

All notable changes to this project are documented here. This project follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## 1.0.0

First stable release. Local-first, agent-agnostic repository understanding,
feature planning, local verification, diagnosis, and evidence — with no
network access and no LLM calls.

**Release-gate status (read this before relying on a claim):**

- Complete: sections 2–4 of the roadmap (M2–M5 and v0.3.0–v0.8.0); clean
  environment install **and** upgrade; `twine check`; documentation
  deliverables and the documentation-quality test; license/dependency notices;
  real-repository validation against six repositories (`.NET`, Java, Python,
  Go, React+Vite, Flutter).
- **Not met:** the with/without-AILDV **benchmark** (only AILDV's own timings
  were measured — `docs/BENCHMARKS.md`) and **three coding-agent integrations**
  validated end to end. See `docs/VALIDATION.md`. The release was prepared with
  these two items documented as outstanding rather than claimed.

Bugs found and fixed during real-repository validation:

- a multi-line or variable-expanded CI script is no longer turned into a
  runnable argv (only the tool name is reported);
- nested Maven/Gradle build roots are detected;
- a missing third-party runner module (`coverage`, `pytest`) is `blocked`,
  never `failed`;
- Windows `.bat`/`.cmd` runners (`npm`, `flutter`, `mvnw`, `gradlew`) launch
  through a screened `cmd.exe` invocation, or are `blocked`;
- `aildv db` detects database drivers declared in `go.mod`.

## 0.9.0

- Feature freeze. Hardening: v0.1.0 command-surface compatibility, no network
  libraries, `127.0.0.1`-only connections, no secrets in tracked files, and
  known/local generated paths, all covered by `tests/test_hardening.py`.
- Clean-environment install validated (wheel built and installed in a fresh
  venv; `--version`/`inspect`/`verify`/`feature plan` run).
- Complete the documentation deliverables (`AGENTS.md` and `docs/*`).
- Declare a CI matrix (Python 3.11–3.13 on Linux and Windows).
- Real-repository validation against six repositories; four bugs found and
  fixed (listed under 1.0.0).

## 0.8.0

- Add adapter interfaces and registries for framework detection, CI providers,
  and verification adapters; `verification_plan` now delegates to them. See
  `docs/EXTENDING.md` for a worked example.
- Add `schema_version` and `command` to machine-readable results, and a
  `--verbose` flag that logs to stderr.
- Add an opt-in, signature-invalidated local cache (`aildv inspect --cache`).
- Harden malformed-config handling and guarantee interrupted runs never render
  as success.

## 0.7.0

- Add `aildv trace "<request>" [path] [--json]`: requirement → files →
  evidence traceability with doc-impact detection and update suggestions.
- Add a feature completion report that separates observed evidence (AILDV
  executed it) from claimed evidence (an agent's statement).
- Add local history: `aildv verify --run --history` records a redacted,
  capped run record in `.aildv/history.json`; `aildv history [path]` shows it.

## 0.6.0

- Add `aildv diagnose <results.json> [--json]`: parse a saved verification
  results file into failure kind, cause, failing tests, files, and per-component
  groups; propose a targeted re-run then the full suite; detect retry loops.
  AILDV never rewrites application code.
- Extend failure classification with `environment` and `api` kinds.

## 0.5.0

- Add a standard handoff template at `ai/handoff.md` (separates observed
  evidence from agent claims).
- Add opt-in thin per-agent pointer files via
  `aildv init --agents claude,gemini,codex,cursor,antigravity`; the canonical
  guidance stays in `AGENTS.md` and `ai/`.
- Add `aildv verify --json --output <file>` for machine-readable results.

## 0.4.0

- Add `aildv api [path] [--json] [--request TEXT]`: discover OpenAPI/Swagger
  definitions and endpoints, match a request to affected endpoints, and list
  Postman/Newman collections.
- Add `aildv api --base <old> --head <new>`: classify OpenAPI contract changes
  as breaking or additive (exit 1 when breaking).
- Add `aildv db [path] [--json]`: database technology, migration tooling, and
  local database services. AILDV only probes `127.0.0.1`; it never connects to
  a remote or production database.
- Attach `failure_kind` (infrastructure/build/integration/test/unknown) to
  failed verification steps so infrastructure problems are distinct from test
  failures.

## v0.3.0

- Add `aildv services [path] [--json]`: discover the Docker Compose service
  graph, published ports/URLs (no secrets), and which services already appear
  to be listening. Start/stop require `--approve` and never start a duplicate
  of a running service; a service that fails to become healthy is reported as
  `service-startup-failed`, distinct from a test `failed`.

## 0.2.0

- Discover literal local test commands in GitLab CI without executing configuration.
- Preserve CI file/job provenance, working directory, and setup prerequisites.
- Classify every CI job (none silently dropped) as `local-unit`, `integration`,
  `api`, `smoke`, `performance`, `external-scan`, `deployment`, `setup`, or
  `unknown`; each non-runnable job carries a human-readable reason.
- Report non-runnable jobs as `unsupported`, `blocked`, or `approval-required`;
  a `planned` step is never rendered as passed before it is executed.
- Keep dependency-installation statements as `prerequisites`, never auto-run.
- Mark Docker Compose, Newman, and JMeter/k6 jobs `approval-required` (or
  `blocked` when the executable is missing); treat AWS/kubectl/terraform jobs
  as unsupported infrastructure, not local tests.
- Add a sanitized real-shape CI regression fixture with Windows/POSIX path and
  quoting coverage.
- Add `aildv feature plan "<request>" [--json]`: deterministic impact report
  (likely components, source files, tests, config, API definitions, docs,
  contracts to preserve, verification commands, explicit Unknowns). No network,
  no LLM, no invented requirements.
- Add `aildv feature context "<request>"`: compact, deterministic context
  bundle for an agent (capped `read_first`, no full-repo dump).
- Add `aildv env [path] [--json]`: read-only local toolchain discovery
  (interpreter + source, test frameworks, manifests, Docker/Compose services,
  env-var names only). Missing dependencies are `blocked` with setup
  recommendations; nothing is installed or started.
- Parse a structured test `summary` (counts + detail) from executed runner
  output; counts are never invented and are parsed from redacted output.
- Keep setup separate from tests and never execute `approval-required` steps;
  timeouts and missing runners never render as success.

## 0.1.0

- Preserve 0.1 inspector and all 52 previously supplied tests.
- Recognize primary ASP.NET Core Web SDK application amid console/test projects.
- Provide grouped project-boundary metadata in inspection JSON and concise CLI output.
- Exclude known generated Flutter plugin files and ASP.NET static vendor libraries.
- Add `aildv init [--dry-run] [--force]` to generate six tool-neutral AI guidance documents without overwriting existing files by default.
- Add `aildv verify [--json] [--run] [--timeout]` for conservative local verification plans and explicitly approved execution.
- Include AILDV Agent Skill instructions, README setup, and cross-language regression tests.
- Does not perform autonomous Docker orchestration or produce/exercise custom E2E tests.
