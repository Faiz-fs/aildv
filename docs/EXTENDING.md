# Extending AILDV

AILDV has three extension points, all defined in `src/aildv/adapters.py`:

| Interface | Registry | Purpose |
| --- | --- | --- |
| `FrameworkDetector` | `FRAMEWORK_DETECTORS` | Recognize a language/framework |
| `CIProvider` | `CI_PROVIDERS` | Discover local steps in a CI format |
| `VerificationAdapter` | `VERIFICATION_ADAPTERS` | Propose local test commands |

Each is a small `Protocol`: implement the methods, append an instance to the
registry, and it is used automatically. The interfaces are intentionally no
more abstract than the concrete adapters require.

## The three interfaces (exact signatures)

```python
class FrameworkDetector(Protocol):
    name: str
    def detect(self, root: Path, info: RepositoryInfo) -> list[str]:
        """Return the framework labels this repository declares."""

class CIProvider(Protocol):
    name: str
    def files(self) -> tuple[str, ...]:
        """Return the CI file names this provider understands."""
    def discover(self, root: Path) -> list[dict[str, Any]]:
        """Return plan steps (never executing CI configuration)."""

class VerificationAdapter(Protocol):
    name: str
    def plan(self, root: Path, info: RepositoryInfo,
             projects: list[dict[str, Any]],
             package_config: dict[str, Any] | None) -> list[dict[str, Any]]:
        """Return planned steps; the caller deduplicates them."""
```

`RepositoryInfo` comes from `aildv.inspector`. `detect` returns plain language
labels (e.g. `"Go"`); `discover`/`plan` return the standard step shape below.
Registries: `FRAMEWORK_DETECTORS`, `CI_PROVIDERS`, `VERIFICATION_ADAPTERS`
(all in `src/aildv/adapters.py`).

### `RepositoryInfo` fields

Passed to every `detect`/`plan` method:

| Field | Type | Meaning |
| --- | --- | --- |
| `path` | `str` | Absolute repository path |
| `languages` | `list[str]` | Detected languages (from manifests) |
| `build_tools` | `list[str]` | Detected build tools |
| `infrastructure` | `list[str]` | Docker, Compose, CI, Terraform, OpenAPI |
| `test_tools` | `list[str]` | Detected test tooling |
| `matched_files` | `dict[str, list[str]]` | Label → repository-relative paths that matched it |
| `files_scanned` | `int` | Files examined |
| `truncated` | `bool` | True when the scan limit was reached |

### Where each registry surfaces

- `VERIFICATION_ADAPTERS` → `verification_plan` (and therefore `aildv verify`,
  `feature plan`, `trace`).
- `CI_PROVIDERS` → `discover_ci_checks`, called by `verification_plan`.
- `FRAMEWORK_DETECTORS` → `adapters.detect_frameworks(root, info)`. This is
  **not yet surfaced by any CLI command**; it is a library-level extension
  point covered by `tests/test_reliability.py`. Wiring it into a command is a
  future change, not a documented behavior.

## Worked example: a Maven CI provider

Suppose you want AILDV to read a fictional `maven-ci.yml`. Implement the
protocol:

```python
from pathlib import Path
from typing import Any

import yaml

from aildv.adapters import CI_PROVIDERS


class MavenCIProvider:
    name = "maven-ci"

    def files(self) -> tuple[str, ...]:
        return ("maven-ci.yml",)

    def discover(self, root: Path) -> list[dict[str, Any]]:
        path = root / "maven-ci.yml"
        if not path.is_file() or path.is_symlink():
            return []
        try:
            document = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError):
            return [{
                "name": "maven-ci", "argv": [], "cwd": str(root),
                "status": "unsupported", "reason": "Cannot parse CI file",
                "category": "unknown", "provenance": "maven-ci",
            }]
        steps = []
        for job, data in (document or {}).items():
            if isinstance(data, dict) and data.get("test") is True:
                steps.append({
                    "name": f"maven-ci: {job}",
                    "argv": ["mvn", "test"],
                    "cwd": str(root),
                    "status": "planned",
                    "category": "local-unit",
                    "provenance": "maven-ci",
                    "run_policy": "explicit-opt-in",
                    "prerequisites": [],
                })
        return steps


CI_PROVIDERS.append(MavenCIProvider())
```

That is the whole change: `verification_plan` calls
`adapters.discover_ci_checks`, which iterates `CI_PROVIDERS`.

## Adding a CI job category

Categories are the *kind* of check a CI job is (`local-unit`, `integration`,
`api`, `smoke`, `performance`, `external-scan`, `deployment`, `setup`,
`unknown`). They are defined in `src/aildv/ci_reader.py`:

- `_CATEGORY_MARKERS` maps a category to the lowercase substrings that select
  it, checked in order (first match wins). Add your category here, ordered
  before any broader one it could be confused with.
- `_DANGEROUS_JOB` lists job-name markers that are never local tests; a
  dangerous job is always `unsupported` and gets a category from the same
  marker table.
- `_EXTERNAL_STATEMENT_TOOLS` maps a command's leading tool to an
  `approval-required` status and a category.

The category is attached to every step the job produces. The status is decided
separately (`planned` only when a supported local command is found;
`approval-required`/`blocked`/`unsupported` otherwise).

The category vocabulary is **open**, not a closed enum: a category is just a
string on the step, and `_CATEGORY_MARKERS` is the only place the built-in set
is defined. Nothing validates a category against a fixed list, so adding one
means adding a marker row — but also add a row to the "Verification categories"
table in `docs/SUPPORT_MATRIX.md` (with its auto-run policy) and to the
"Categories" list in `docs/ARCHITECTURE.md`. `_category_hints` checks the
marker table in order and returns the first match, or `None` (the caller then
defaults to `local-unit` for a runnable command, `setup`/`unknown` otherwise).

Tests you must add (`tests/test_ci_categories.py`):

1. A fixture job that should map to the new category, asserting both
   `category` and `status`.
2. A job that must **not** map to it (ordering guard).
3. If the category is non-runnable, assert it never executes under `--run`.

See `docs/TESTING.md` for the fixture layout and Windows/POSIX rules.

## Rules every adapter must follow

1. **Never execute anything.** Adapters only *discover* and *propose*.
2. **Return the standard step shape**: `name`, `argv` (a list, never a shell
   string), `cwd`, `status`, `category`, and — for non-runnable steps — a
   human-readable `reason`. A step that needs Docker/external services is
   `approval-required`, never `planned`.
3. **Never invent a pass.** Only `execute_plan` sets `passed`/`failed`, and
   only after a real process exits.
4. **Read bounded, regular files only**; skip symlinks and oversized files.
5. **No secrets.** Never read or return environment-variable values.
6. **Be deterministic.** Sort outputs; the same repository must yield the same
   plan.

## Tests every adapter needs

Add a test module under `tests/` (see `tests/test_reliability.py` for the
registry pattern and `tests/test_ci_categories.py` for CI fixtures):

1. The adapter's happy path produces the expected step(s).
2. A malformed/oversized/symlinked input is handled without raising.
3. A dangerous or non-local command is `unsupported`/`approval-required`, not
   `planned`.
4. Registering the adapter changes `verification_plan` / `discover_ci_checks`
   output (proving the registry is wired).

## Adding a real-shape fixture

Put sanitized CI files under `tests/ci-fixtures/<name>/` (no secrets, no real
hostnames) and assert categorization, statuses, working directory, and quoting.
See `docs/TESTING.md`.
