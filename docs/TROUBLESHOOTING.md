# Troubleshooting

## "No supported verification commands detected"

AILDV only proposes commands it recognizes from evidence (a manifest plus a
matching test runner) or a literal local command in GitLab CI. If nothing is
detected:

- Check `aildv inspect .` — is a manifest and a test runner present?
- Check `aildv verify .` — are steps shown as `unsupported`? Each carries a
  reason (dynamic/inherited job, shell chaining, no local command).
- Review the repository's CI manually; AILDV does not guess.

## A step is `blocked`

`blocked` means a dependency is missing, not that the test failed:

- `Executable unavailable: <tool>` — install the tool or add it to `PATH`.
- `Python module unavailable: pytest` — install the project's test
  dependencies in the selected interpreter.
- `AILDV_PYTHON` points at the wrong interpreter — unset it or point it at the
  right one.

`aildv env .` lists what is missing and recommends setup steps; AILDV never
installs anything.

## A step is `approval-required`

The step needs Docker, an external API, AWS, or a similar service. AILDV
classifies it but never runs it automatically. Run it yourself in an approved,
isolated environment if you need it.

## `services --start` refuses to run

Start/stop require explicit approval: add `--approve`. AILDV also refuses to
start a service that is already listening on its published port.

## `service-startup-failed`

The Compose command failed, or a service did not become healthy within the
timeout. This is distinct from a test failure. Check `docker compose ps` and
the service logs; the failure is not a test result.

## A verification failure looks like an infrastructure problem

Look at `failure_kind` on the step: `infrastructure` means a service/port/
connection problem, not a broken test. Start the required services
(`aildv services`) and re-run.

## `aildv diagnose` says "No failed steps"

The results file has no `failed` steps. Make sure you passed the file written
by `verify --run --output` (a plan-only file has no failures).

## The cache returns stale results

The cache is invalidated by a change to any file's path, size, or mtime. If you
suspect staleness, delete `.aildv/cache.json` or re-run without `--cache`.

## Windows path or quoting surprises

`cd app\sub` resolves on Windows but not POSIX. Quoted paths (`cd "app"`) work
on both. If a CI working directory is reported `unsupported`, the path is
outside the repository or does not exist.

## A secret appeared in output

That is a bug. Redaction is best-effort and covers known formats; report the
exact command and output (with the secret removed) so the pattern can be added.
Never paste a real secret into an issue.
