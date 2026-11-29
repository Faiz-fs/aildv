# Contributing with AI tools (optional)

AILDV was built with help from three optional third-party tools. **None of them
is required**, and none is a dependency of the project. The canonical guidance
for working on AILDV lives in `AGENTS.md` and `docs/`; a future contributor
without any of these tools can continue using only those.

## napkin — a per-repo runbook of mistakes and fixes

A scratchpad of gotchas (Windows/POSIX paths, CI parsing, fixture conventions)
kept at `.claude/napkin.md`. Read it at the start of a session; add an entry
when you make a mistake or hit a surprise. Each entry has a date, a short rule
title, and a `Do instead:` line. Promote durable rules into `docs/TESTING.md`,
`docs/EXTENDING.md`, or `AGENTS.md` and delete them from the napkin.

Setup (Claude Code): `git clone https://github.com/blader/napkin.git ~/.claude/skills/napkin`.

## claude-mem — cross-session memory

Optional memory of past sessions. Treat it as a hint, never as evidence:
re-verify any remembered fact against the current code and tests. Never report
a gate as passed because memory says it was. Do not display raw CI files,
`.env` content, or unredacted command output while validating real
repositories, and never export or share the memory store.

Setup: `/plugin marketplace add thedotmack/claude-mem` then
`/plugin install claude-mem` (needs Node.js 18+).

## ponytail — minimal-code discipline

A "write the least code that correctly solves the problem" review. Useful for
finding bloat, but it must **not** reduce: safety and redaction code, approval
checks, `shell=False`, timeouts, output limits, path-escape checks, tests, the
documentation deliverables, output contracts, or the adapter interfaces. If
ponytail's advice conflicts with a gate, the gate wins.

Setup: `/plugin marketplace add DietrichGebert/ponytail` then
`/plugin install ponytail@ponytail`.

## Fallbacks

If a tool is not installed or not working, continue without it and rely on
`AGENTS.md` and `docs/`. Do not quote any tool's published savings, and do not
claim AILDV benefited from any of them: only numbers measured in
`docs/BENCHMARKS.md` may be cited.
