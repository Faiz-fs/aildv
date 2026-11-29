# Workflows (end to end)

Concrete sequences for the common jobs. Replace `D:\repo\project` with your
repository path.

## 1. First contact with a repository

```powershell
aildv inspect D:\repo\project
aildv env D:\repo\project
aildv verify D:\repo\project
```

`inspect` tells you what the repository is; `env` tells you what is installed
and what is `blocked`; `verify` previews the local checks without running them.

## 2. Onboard an agent

```powershell
aildv init D:\repo\project --dry-run
aildv init D:\repo\project
aildv init D:\repo\project --agents claude,cursor
```

Writes `AGENTS.md` and `ai/*` (including `ai/handoff.md`), never overwriting
existing files. The per-agent files are thin pointers to `AGENTS.md`.

## 3. Plan a feature

```powershell
aildv feature plan "add caching to the order service" D:\repo\project
aildv feature context "add caching to the order service" D:\repo\project --json
```

The plan lists likely components, files, tests, config, API definitions, docs,
contracts to preserve, verification commands, and an explicit **Unknowns**
section. The context bundle is a small, deterministic reading list.

## 4. Verify locally, then diagnose

```powershell
aildv verify D:\repo\project --run --json --output results.json
aildv diagnose results.json
```

`verify --run` executes only `planned` steps and records exit codes, durations,
capped/redacted output, and a parsed summary. `diagnose` turns failures into a
cause, failing tests, files, a targeted-then-full recovery plan, and a
retry-loop warning. AILDV never edits your code.

## 5. API and database work

```powershell
aildv api D:\repo\project --request "update the orders endpoint"
aildv api D:\repo\project --base old-openapi.yml --head new-openapi.yml
aildv db D:\repo\project
```

The contract diff exits 1 when breaking changes exist, so it can gate a change.
Database discovery is local-only.

## 6. Services and integration tests

```powershell
aildv services D:\repo\project
aildv services D:\repo\project --start --approve
aildv verify D:\repo\project --run
aildv services D:\repo\project --stop --approve
```

Start/stop require `--approve`; a service already listening is never started
again. A service that fails to start is reported distinctly from a test
failure.

## 7. Traceability and handoff

```powershell
aildv verify D:\repo\project --run --json --output results.json --history
aildv trace "add caching to the order service" D:\repo\project --results results.json
aildv history D:\repo\project
```

`trace` links the requirement to files and to observed evidence, suggests docs
to update, and produces a completion report that keeps observed evidence
separate from agent claims. Fill in `ai/handoff.md` from the result.

## 8. A typical agent loop

1. `aildv feature plan "<request>" .` — scope the change.
2. Read the listed files; make the change.
3. `aildv verify . --run --json --output results.json` — run local checks.
4. `aildv diagnose results.json` — if anything failed.
5. `aildv trace "<request>" . --results results.json` — confirm evidence and
   docs, then hand off with `ai/handoff.md`.
