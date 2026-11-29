# Configuration

AILDV needs almost no configuration. It reads the repository as it is and
accepts a small number of environment variables and local files.

## Environment variables

| Name | Effect |
| --- | --- |
| `AILDV_PYTHON` | Interpreter used to run Python checks. Highest priority. |
| `VIRTUAL_ENV` | Used to locate the active virtual environment's interpreter. |

Interpreter selection order: `AILDV_PYTHON` → a local `.venv`/`venv` →
`VIRTUAL_ENV` → `sys.executable`.

AILDV never reads or prints the **values** of any other environment variable.

## Local files AILDV creates

| Path | Purpose | Committed? |
| --- | --- | --- |
| `.aildv/cache.json` | Opt-in inspection cache (`inspect --cache`) | No — add `.aildv/` to `.gitignore` |
| `.aildv/history.json` | Local run history (`verify --run --history`) | No |

Both are excluded from the repository signature, so writing them never
invalidates the cache. A malformed cache/history file is treated as empty.

## Files AILDV reads

- Manifests: `go.mod`, `pom.xml`, `build.gradle(.kts)`, `*.csproj`/`*.fsproj`,
  `pyproject.toml`, `requirements*.txt`, `package.json`, `pubspec.yaml`.
- CI: `.gitlab-ci.yml`, `.gitlab-ci.yaml`.
- Containers: `docker-compose.yml`/`.yaml`, `compose.yml`/`.yaml`,
  `docker-compose.*.yml`.
- API: `openapi.{yml,yaml,json}`, `swagger.{yml,yaml,json}`, `*openapi*.{yml,yaml}`.
- All reads are bounded (256 KiB–1 MiB depending on the file) and skip
  symlinks.

## Generated files (`aildv init`)

`AGENTS.md`, `ai/workflow.md`, `ai/repository.md`, `ai/test-matrix.md`,
`ai/qa-test-guide.md`, `ai/report-template.md`, `ai/handoff.md`, and — only
with `--agents` — `CLAUDE.md`, `GEMINI.md`, `CODEX.md`,
`.cursor/rules/aildv.mdc`, `.antigravity/rules.md`.

Existing files are preserved unless `--force` is supplied. AILDV refuses to
write outside the repository or through a symlinked directory.

## Backward-compatibility policy

- CLI commands, flags, JSON keys, and exit codes are preserved across versions.
- New JSON fields may be added; existing ones are never renamed or removed.
- A breaking change requires a documented decision in `docs/DECISIONS.md` and
  explicit human approval before release.
- The package version has a single source of truth (`pyproject.toml`);
  `get_version()` reads installed metadata and the CLI fallback is kept in sync.
