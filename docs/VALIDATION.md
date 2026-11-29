# Real-repository validation

Status: **discovery validated against six real repositories; benchmarks and
coding-agent integrations are still outstanding** (see the bottom of this
file). Support-matrix confidence reflects exactly what is recorded here.

Environment: Windows 11, Python 3.13, `aildv` 0.9.0. Reproducible with
`python tools/validate_repos.py`.

## Summary

| Repository | Type | Inspection | Verification (plan) | Execution |
| --- | --- | --- | --- | --- |
| `emsiauth-master` | .NET / ASP.NET Core | Correct | `dotnet test` planned; deploy/docker CI unsupported | Blocked (`dotnet` not installed) |
| `lens-api-build-master` | Java / Gradle | Correct (nested build root) | `gradle test` planned | Blocked (`gradle` not installed) |
| `salary-boosting-skills-master` | Python | Correct | `unittest` via CI planned; docker job blocked | Blocked (`coverage` not installed) |
| `tasks-api-master` | Go | Correct | `go test` planned | Blocked (`go` not installed) |
| `hisaab-web` | React + Vite | Correct | `npm run lint` planned | **Ran**: `failed`, real ESLint errors (exit 1) |
| `hisaab` | Flutter | Correct | `flutter test` planned | **Ran**: `passed`, 9 tests (exit 0) |

## Per repository

### .NET — `emsiauth-master`

- Detected: language `.NET`, `.NET SDK`, infrastructure Docker/Compose/GitLab
  CI/Terraform, test tooling `.NET tests`.
- Primary project: `emsiauth` — the ASP.NET Core Web SDK app, correctly chosen
  over the console (`datatransfer`) and test (`Tests`) projects.
- Verification: `dotnet test .../Tests.csproj` planned; the multi-line
  `Build Service` docker job `unsupported`; three `Deploy AWS-*` jobs
  `unsupported` with reasons.
- Missed: nothing. Execution blocked because `dotnet` is not on `PATH`
  (reported `blocked`, not `failed`).

### Java — `lens-api-build-master`

- Detected: Java (+ a supporting Python utility), Gradle, Docker/GitLab
  CI/Terraform, `Java tests`.
- Primary project: `lensapi`.
- **Missed, then fixed:** the Gradle build file is nested at
  `lensapi/build.gradle`, and the Java adapter only looked at the repository
  root, so no test command was proposed. The adapter now finds every Maven and
  Gradle build root; `gradle test` is planned with `cwd=lensapi`.
- Deploy/ECR/terraform/Snyk jobs are `unsupported`/`approval-required` with
  reasons; the `curl https://static.snyk.io/...` job is `approval-required`
  ("references an external service").

### Python — `salary-boosting-skills-master`

- Detected: Python, Docker/Compose/GitLab CI/OpenAPI/Terraform, JMeter,
  Postman/Newman, `unittest`.
- Primary project: `app` (the CI's `cd app` target).
- Verification: 18 jobs, none silently dropped. `unit-tests` →
  `python -m coverage run ... -m unittest` planned; `integration-tests` →
  `blocked` (Docker Compose); `kodem`, `deploy-ecr`, `docker-build`,
  `switch-traffic`, `owasp_scan`, `upload-docs`, `destroy-ecr`,
  `track-deploy-*` → `unsupported` (deployment/lifecycle/scan);
  `test-api`/`smoke-tests` → `api`; `performance-tests` → `performance`.
- **Missed, then fixed:** running the plan reported the missing `coverage`
  module as `failed`. Missing third-party runner modules are now `blocked`
  (never `failed`), so the step reports `blocked: Python module unavailable:
  coverage`.

### Go — `tasks-api-master`

- Detected: Go (+ a supporting Java utility), Go modules/Maven,
  Docker/Compose/GitLab CI/OpenAPI/Terraform, `Go tests`, JMeter,
  Postman/Newman.
- Primary project: `.` (Go).
- Verification: `go test ./...` planned plus the CI unit job
  (`go test ./tests -coverpkg=...`); integration `blocked` (Docker Compose);
  deploy/ECR jobs `unsupported`.
- `performance-tests` is `unsupported` because it does `cd $JMETER_HOME/lib`
  — an unresolvable variable, correctly refused rather than guessed.
- **Missed, then fixed:** `aildv db` reported no database although the module
  uses MongoDB. `go.mod` is now parsed for database drivers, and MongoDB is
  reported.

### React + Vite — `hisaab-web`

- Detected: Node.js, npm ecosystem, primary `.` (JavaScript/Node.js).
- Verification: `npm run lint` planned (no `test` script exists).
- **Executed:** `npm run lint` ran via `cmd.exe` (see the Windows batch note
  below) and correctly reported `failed`, exit 1, with the project's real
  ESLint errors. AILDV did not mask the failure.

### Flutter — `hisaab`

- Detected: Flutter/Dart (+ the Android Gradle module as supporting),
  Flutter/Pub, `Flutter tests`. Primary `.` — the Android module did not
  override the Flutter app.
- **Executed:** `flutter test` ran and reported `passed`, exit 0, 9 tests,
  summary "All tests passed".

## Bugs found by real-repository validation (all fixed with regression tests)

1. **Multi-line / variable-expanded CI scripts became a runnable argv.**
   A multi-line `docker build ... push ... if [...]` script was turned into a
   long argv and displayed. Now such a statement is `unsupported` and only the
   tool name is reported, so no script text or expanded value can be shown
   (`tests/test_ci_categories.py`).
2. **Nested Java build roots were ignored** (see Java above).
3. **A missing third-party runner module was `failed` instead of `blocked`**
   (see Python above).
4. **Windows `.bat`/`.cmd` runners could not be launched** (`flutter`, `npm`,
   `mvnw.cmd`, `gradlew.bat` all resolve to a batch file, which Windows cannot
   start without a shell). AILDV now launches them through
   `cmd.exe /d /s /c <resolved path> <args>` **only** when the resolved path is
   shell-safe and every argument is free of cmd metacharacters; otherwise the
   step is `blocked`. Nothing is ever passed to a shell as a string.

## Outstanding for the release gate

1. **Benchmarks** — not run. See `docs/BENCHMARKS.md` for the procedure and
   the recording template. No numbers are claimed anywhere.
2. **Coding-agent integrations** — none validated end to end. To validate one:
   `aildv init <repo> --agents <agent>`, then have the agent use
   `feature plan` / `verify --run --json` / `diagnose` and record whether its
   work and AILDV's evidence matched reality.
3. **Execution** for .NET, Java, Go, and Python was `blocked` here only because
   the SDK/runner is not installed on this machine; re-run
   `aildv verify <repo> --run` where those tools are present to complete the
   execution column.
