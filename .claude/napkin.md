# napkin — AILDV runbook of mistakes and fixes

Scratchpad, not documentation. Promote durable rules into `docs/TESTING.md`,
`docs/EXTENDING.md`, or `AGENTS.md` and delete them here. No secrets, real
hostnames, or customer data.

## Windows / POSIX path and quoting

- 2026-11-29 — `cd app` only resolves when the target directory exists; a CI
  fixture with `cd app` needs a real `app/` directory (with a tracked file).
  Do instead: add a placeholder file under the fixture's `cd` target.
  (Promoted to `docs/TESTING.md`.)

## CI parsing gotchas

- 2026-11-29 — A job that reaches Docker/Newman/JMeter must be classified
  before the generic "record as prerequisite" branch, or the command is lost.
  Do instead: check `_external_service_statement` before appending prerequisites.
- 2026-11-29 — Dangerous/lifecycle jobs must be reported for every stage, not
  only the default test stage, or they are silently dropped.
  (Promoted to `docs/EXTENDING.md` rules.)

## Test and fixture conventions

- 2026-11-29 — Docker/Newman/JMeter availability is host-dependent, so status
  is `approval-required` or `blocked` depending on `shutil.which`.
  Do instead: `monkeypatch` `shutil.which` to make those tests deterministic.
  (Promoted to `docs/TESTING.md`.)

## Repo / toolchain surprises

- 2026-11-29 — `git add` normalizes CRLF-only differences, so files that look
  modified in `git status` may not appear staged (no real content change).
  Do instead: check `git diff --stat` before assuming a change was lost.
- 2026-11-29 — The working tree was reset once mid-session, dropping an edit
  (`import re` in `verification.py`), and two tests appeared that were not
  written here. Re-verify file state after an interruption before continuing.
  Do instead: re-read the file (or run the tests) after any interruption.
