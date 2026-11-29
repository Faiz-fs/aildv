# napkin — AILDV runbook of mistakes and fixes

Scratchpad, not documentation. Promote durable rules into `docs/TESTING.md`,
`docs/EXTENDING.md`, or `AGENTS.md` and delete them here. No secrets, real
hostnames, or customer data.

## Windows / POSIX path and quoting

- 2026-11-29 — `cd app` only resolves when the target directory actually
  exists. A CI fixture with `cd app` needs a real `app/` directory (with a
  tracked file) or the job is reported `unsupported`.
  Do instead: add a placeholder file under the fixture's `cd` target.
- 2026-11-29 — `cd app\sub` resolves on Windows but not POSIX (backslash is a
  literal filename character there). Platform-specific tests must be
  `skipif`-guarded on `sys.platform`.
  Do instead: assert the Windows behaviour only under `sys.platform == "win32"`.

## CI parsing gotchas

- 2026-11-29 — Dangerous/lifecycle jobs (deploy, destroy, docker-build, owasp,
  kodem, …) must be reported for every stage, not only the default test stage;
  the earlier code silently dropped them outside the test stage.
  Do instead: emit `unsupported` with a reason for every job-like entry.
- 2026-11-29 — A job that reaches Docker/Newman/JMeter must be classified
  before the generic "record as prerequisite" branch, or the command is lost.
  Do instead: check `_external_service_statement` before appending prerequisites.

## Test and fixture conventions

- 2026-11-29 — Real-shape CI fixtures live at
  `tests/ci-fixtures/<name>/.gitlab-ci.yml`; `discover_gitlab_checks` reads
  only the CI file, so extra fixture files are harmless.
  Do instead: put the fixture in a directory that looks like a repo root.
- 2026-11-29 — Docker/Newman/JMeter availability is host-dependent, so status
  is `approval-required` or `blocked` depending on `shutil.which`.
  Do instead: `monkeypatch` `shutil.which` to make those tests deterministic.

## Output-contract traps

- 2026-11-29 — New result fields must be additive (`category`, `reason`,
  `summary`); never rename or remove existing keys.
  Do instead: add keys, keep old ones, and assert old shapes in tests.
- 2026-11-29 — A `planned` step must never render as `passed` before it is
  executed; only a real zero exit code is `passed`.
  Do instead: keep preview and execution statuses distinct.

## Repo / toolchain surprises

- 2026-11-29 — `git add` normalizes CRLF-only differences, so files that look
  modified in `git status` may not appear staged (no real content change).
  Do instead: check `git diff --stat` before assuming a change was lost.
- 2026-11-29 — The working tree was reset once mid-session, dropping an edit
  (`import re`). Re-verify file state after an interruption before continuing.
  Do instead: re-read the file (or run the tests) after any interruption.
