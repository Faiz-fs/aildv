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
