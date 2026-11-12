---
name: aildv-onboard
description: Inspect an existing repository and prepare short, tool-neutral instructions for AI-assisted local development and verification.
---

# AILDV repository onboarding

Use the installed `aildv` CLI; do not assume project conventions from filenames alone.

1. Run `aildv inspect <repo> --json` and review `classification.primary_project`, supporting projects, test tools, and `truncated`.
2. If project selection is ambiguous, inspect the actual manifests, service entry points, and CI definitions before deciding.
3. Run `aildv init <repo> --dry-run` to preview generated documents.
4. With user consent, run `aildv init <repo>` to create missing `AGENTS.md` and `ai/*.md`; never use `--force` without explicit consent to replace existing docs.
5. Review `ai/repository.md` and `ai/test-matrix.md` for incorrect assumptions, and amend via scoped changes.
6. Preview `aildv verify <repo>`; execute only with user authorization via `--run` and an appropriate isolated local environment.
7. Record commands actually executed, pass/fail/skip states, and unresolved QA in `ai/report-template.md`.

Never imply the tool runs Docker, database migrations, E2E/load/security automation or deployment; those steps require separately reviewed workflows. Protect private configuration and credentials.
