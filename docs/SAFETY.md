# Safety

AILDV is designed so that the dangerous thing is hard to do by accident.

## What AILDV will never run

- Deployment, destroy, traffic-switching, or release jobs.
- External security scans (OWASP, Snyk, Trivy, …).
- Remote or production database connections.
- Anything that is not a literal, recognized local test command.
- Shell-chained, dynamic, inherited, or variable-expanded CI commands.

Jobs matching these are reported as `unsupported` (with a reason) or
`approval-required` and are never executed, even with `--run`.

## Execution boundaries

1. **Opt-in execution.** `verify` is a side-effect-free preview unless `--run`
   is supplied. `services` is read-only unless `--start`/`--stop` is supplied.
2. **Explicit approval.** `services --start/--stop` additionally requires
   `--approve`; without it AILDV refuses (exit 2) and runs nothing.
3. **No shell.** Every executed command is an argument array with
   `shell=False`. AILDV never builds a shell string.
   - *Windows batch runners:* `npm`, `flutter`, `mvnw.cmd`, and `gradlew.bat`
     resolve to `.bat`/`.cmd` files, which Windows cannot start without a
     shell. AILDV launches these through `cmd.exe /d /s /c <resolved path>
     <args>` **only** when the resolved path is shell-safe (no spaces or
     quotes) and **every** argument is free of cmd metacharacters
     (`& | < > ^ % ! ( ) "` backtick, CR/LF). If either check fails, the step
     is `blocked` — never run. No argument is ever passed as a shell string;
     the guard is a strict allow-by-exclusion screen, and `launched_via` is
     recorded on the result.
4. **Timeouts.** Every executed step has a per-step timeout (default 300s for
   `verify`, 60s for `services`).
5. **Output caps.** Captured output is truncated (6 KiB for verification) so a
   runaway process cannot flood a report.
6. **No duplicates.** A Compose service already listening on its published port
   is never started again.
7. **Distinct failures.** A service that fails to start is
   `service-startup-failed`; an unreachable dependency is `failure_kind:
   infrastructure`. Neither is reported as a test failure.

## Approval model

| Action | Required |
| --- | --- |
| Inspect, plan, feature analysis, env, api, db, diagnose, history | none (read-only) |
| `verify --run` | explicit `--run` |
| `services --start` / `--stop` | `--start`/`--stop` **and** `--approve` |
| Publish, tag, push | human approval outside AILDV |

## Redaction rules

- All diagnostics and stored output pass through `redaction.redact` /
  `redact_data`.
- Known secret formats are masked: AWS keys, bearer/basic/token authorization
  headers, `password`/`token`/`api_key`/`client_secret`/`private_key`
  assignments, JSON fields, query parameters, and secret CLI flags.
- Environment-variable **names** may be reported; **values** are never read or
  printed.
- Test summaries are parsed from already-redacted output, so a summary cannot
  reintroduce a secret.
- Redaction is best-effort: it cannot guarantee removal of an arbitrary secret
  with no recognizable context. Do not use it as permission to print complete
  environments.

## Local-only networking

The only network operations are TCP connects to `127.0.0.1` (service and
database health probes). There is no HTTP client, no DNS lookup, and no LLM
call anywhere in the source. A regression test asserts this.

## Running against untrusted repositories

`verify --run` executes repository-controlled commands (test runners and
declared scripts). Run it only in a safe, isolated development environment.
AILDV does not sandbox the commands it runs; it only refuses the categories
listed above.
