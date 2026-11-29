# Support matrix

Confidence levels:

- **Stable** — implemented, tested, and validated on a real repository
  (see `docs/VALIDATION.md`).
- **Experimental** — implemented and covered by synthetic tests, but not yet
  validated on a real repository. Behavior may change.
- **Unsupported** — not implemented.

> Real-repository validation is incomplete (see `docs/VALIDATION.md`). Only the
> Python/pytest row is Stable; everything else is Experimental until a human
> runs the validation steps listed there.

## Languages / frameworks

| Language / framework | Inspection | Local verification | Status |
| --- | --- | --- | --- |
| Python (pytest) | Yes | Yes | **Stable** (validated on the AILDV repo) |
| Python (unittest) | Yes | Yes (via CI discovery) | Experimental |
| Go (go test) | Yes | Yes | Experimental |
| Java (Maven / Gradle) | Yes | Yes | Experimental |
| .NET / C# (dotnet test) | Yes | Yes | Experimental |
| Flutter / Dart (flutter test) | Yes | Yes | Experimental |
| Node.js / JS / TS (npm/pnpm/yarn/bun) | Yes | Yes (declared scripts) | Experimental |
| React / Vite / Next / Vue / Angular / Svelte | Yes (package.json) | via npm scripts | Experimental |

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
