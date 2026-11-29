# Limitations

AILDV is honest about what it does not do. Nothing here is a bug report; it is
the current boundary of the tool.

## Discovery

- Language/framework detection is based on manifest and filename patterns, not
  a dependency graph. Monorepos, dynamic MSBuild imports, nonstandard layouts,
  nested frontend workspaces, and custom scripts can need manual
  interpretation.
- The primary project stays unknown when several plausible applications exist
  without strong evidence.
- The inspector caps matched examples per label and the overall file scan; a
  truncated scan warns you, and a tool not detected is not proof it is absent.
- GitLab CI `include`, `extends`, conditional `rules`, shell expansion, and
  CI-only environments are not resolved. Only literal local commands are
  discovered.
- GitHub Actions and other CI providers are not implemented (the adapter
  interface exists; see `docs/EXTENDING.md`).

## Feature analysis

- `feature plan` is heuristic (path/keyword/manifest matching). It is not a
  dependency graph and does not understand semantics.
- It never invents requirements; anything it cannot determine is listed under
  `unknowns`.

## Execution

- Only `planned` steps run, and only with `--run`. `approval-required` steps
  (Docker, external APIs, AWS) are never executed.
- AILDV does not sandbox the commands it runs; run against untrusted
  repositories only in an isolated environment.
- Test summaries are parsed from common runner output; unknown runners yield
  `summary: null`.
- `failure_kind` is a text heuristic over captured output.

## Services and databases

- Only Docker Compose is understood.
- Health checks are TCP-connect probes on published ports; a service without
  published ports is treated as started.
- Database discovery is local-only by design; AILDV cannot and will not verify
  a remote or production database.

## API contracts

- Contract diffing compares two supplied OpenAPI documents; AILDV does not
  fetch a baseline from git or a registry, and does not resolve JSON Schema
  `$ref`s.

## Not implemented

- Code generation, autonomous repair, or rewriting application code.
- Deployment, traffic switching, or release management.
- Broad security scanning.
- Network access or LLM calls of any kind.

## Validation status

Real-repository validation and benchmarks are **not yet complete**; see
`docs/VALIDATION.md` and `docs/BENCHMARKS.md`. Until they are, treat
non-Python support as experimental.
