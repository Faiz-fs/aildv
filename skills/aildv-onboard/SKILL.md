---
name: aildv-onboard
description: Inspect an existing repository and prepare short, tool-neutral instructions for AI-assisted local development and verification.
---

# AILDV repository onboarding

Use the installed `aildv` CLI; do not assume project conventions from filenames
alone. AILDV is read-only unless you pass `--run` (and `--approve` for
services).

1. Run `aildv inspect <repo> --json` and review `classification.primary_project`,
   supporting projects, test tools, and `truncated`.
2. If project selection is ambiguous, inspect the actual manifests, service
   entry points, and CI definitions before deciding.
3. Run `aildv env <repo>` to see the interpreter, installed test frameworks,
   Docker/Compose services, and anything `blocked`. AILDV never installs
   anything; act on the recommendations yourself.
4. Run `aildv init <repo> --dry-run` to preview generated documents.
5. With user consent, run `aildv init <repo>` to create missing `AGENTS.md`,
   `ai/*.md`, and `ai/handoff.md`; never use `--force` without explicit consent
   to replace existing docs. Add `--agents claude,cursor` only if the user
   wants thin per-agent pointer files.
6. Review `ai/repository.md` and `ai/test-matrix.md` for incorrect assumptions,
   and amend via scoped changes.
7. Preview `aildv verify <repo>`; execute only with user authorization via
   `--run` in an isolated local environment. Add `--json --output results.json`
   to capture machine-readable results.
8. For a feature request, use `aildv feature plan "<request>" <repo>` (and
   `aildv feature context` for a small reading list). Treat the `unknowns`
   section as work to confirm with the user.
9. If checks fail, run `aildv diagnose results.json` for a cause, failing
   tests, files, and a targeted-then-full recovery plan. AILDV never rewrites
   application code.
10. Record commands actually executed, pass/fail/skip states, and unresolved QA
    in `ai/report-template.md`, and hand off with `ai/handoff.md`.

Never imply the tool runs Docker, database migrations, E2E/load/security
automation, or deployment; those steps require separately reviewed workflows.
Never let an agent's claim stand in for observed evidence. Protect private
configuration and credentials: AILDV reports environment-variable names only.
