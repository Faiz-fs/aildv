# Support matrix

Confidence levels:

- **Stable** — implemented, tested, and validated on a real repository
  (see `docs/VALIDATION.md`).
- **Experimental** — implemented and covered by synthetic tests, but not yet
  validated on a real repository. Behavior may change.
- **Unsupported** — not implemented.

> Inspection is validated on six real repositories (see `docs/VALIDATION.md`).
> Execution is validated only where a real command actually ran; rows marked
> "execution not validated" were `blocked` because the SDK/runner was not
> installed on the validation machine.

## Languages / frameworks

| Language / framework | Inspection | Execution | Status |
| --- | --- | --- | --- |
| Python (pytest) | Validated | Validated (AILDV's own suite) | **Stable** |
| Python (unittest via CI) | Validated | Blocked (missing `coverage`) | **Experimental** |
| Flutter / Dart (flutter test) | Validated | Validated (9 tests passed) | **Stable** |
| Node.js / JS / TS (declared scripts) | Validated | Validated (`npm run lint` ran) | **Stable** |
| Go (go test) | Validated | Not validated (`go` not installed) | **Experimental** |
| Java (Maven / Gradle, incl. nested) | Validated | Not validated (`gradle` not installed) | **Experimental** |
| .NET / C# (dotnet test) | Validated | Not validated (`dotnet` not installed) | **Experimental** |
| React / Vite / Next / Vue / Angular / Svelte | Validated (package.json) | via npm scripts | **Experimental** |

Execution on Windows for `npm`, `flutter`, `mvnw`/`gradlew` goes through a
screened `cmd.exe` launch (see `docs/SAFETY.md`); steps whose arguments contain
shell metacharacters are `blocked`.

## CI providers

| Provider | Discovery | Status |
| --- | --- | --- |
| GitLab CI | Job classification + local commands | Experimental |
| GitHub Actions | — | Unsupported (adapter interface exists) |

## Verification categories

| Category | Auto-run | Notes |
| --- | --- | --- |
| `local-unit` | Yes (`--run`) | Literal local test commands |
| `integration` | No | `approval-required` (Docker/services) |
| `api` | No | `approval-required` (Newman) |
| `smoke` | Yes if a local command | Otherwise classified |
| `performance` | No | `approval-required` (JMeter/k6) |
| `external-scan` | No | `unsupported` |
| `deployment` | No | `unsupported` |
| `setup` | No | Prerequisites only |
| `unknown` | No | Reason reported |

## Other capabilities

| Capability | Status |
| --- | --- |
| Repository inspection | Stable |
| Feature impact analysis | Experimental |
| Local environment discovery | Experimental |
| Local verification execution | Stable (Python/pytest validated) |
| Compose service discovery | Experimental |
| Compose start/stop | Experimental (not validated against a live daemon) |
| OpenAPI discovery + contract diff | Experimental |
| Database tech / migration detection | Experimental |
| Failure diagnosis and recovery | Experimental |
| Traceability, completion report, history | Experimental |
| Adapter interfaces (framework/CI/verification) | Experimental |

## How a row becomes Stable

A framework moves to Stable only after it is validated on a real repository of
that type, with the result recorded in `docs/VALIDATION.md` (what was detected,
what was missed, what was fixed).
