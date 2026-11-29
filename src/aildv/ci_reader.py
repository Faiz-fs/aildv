"""Read GitLab CI test commands without executing CI configuration or scripts."""

from __future__ import annotations

import re
import shlex
import shutil
from pathlib import Path
from typing import Any

import yaml

from aildv.redaction import redact_data

_CI_FILES = (".gitlab-ci.yml", ".gitlab-ci.yaml")
_RESERVED = {
    "stages",
    "variables",
    "include",
    "default",
    "workflow",
    "image",
    "services",
    "before_script",
    "after_script",
    "cache",
    "pages",
    "spec",
}
_MAX_SIZE = 512_000
_MAX_COMMANDS = 100
_SAFE_TOOLS = {
    "python",
    "python3",
    "go",
    "dotnet",
    "flutter",
    "mvn",
    "gradle",
    "npm",
    "pnpm",
    "yarn",
    "bun",
}

# These characters/operators require shell interpretation. AILDV does not
# evaluate shell expressions when discovering commands.
_SHELL_CONTROL = re.compile(r"(?:&&|\|\||[|;><`])")
_TEST_WORDS = re.compile(r"\b(test|tests|pytest|unittest|coverage)\b", re.IGNORECASE)
_SETUP_PREFIXES = (
    "pip install ",
    "pip3 install ",
    "python -m pip install ",
    "python3 -m pip install ",
    "npm install",
    "npm ci",
    "pnpm install",
    "yarn install",
    "go mod download",
)

# Job-name markers that are never local test commands, whatever their stage.
_DANGEROUS_JOB = (
    "kodem",
    "deploy",
    "destroy",
    "switch-traffic",
    "track-deploy",
    "upload-docs",
    "docker-build",
    "owasp",
)

# Statements that reach an external service or runtime and are therefore
# classified but never auto-run by AILDV.
_EXTERNAL_STATEMENT_TOOLS = {
    "docker": ("approval-required", "integration", "requires Docker; not auto-run"),
    "docker-compose": ("approval-required", "integration", "requires Docker Compose; not auto-run"),
    "newman": ("approval-required", "api", "Newman API tests are not auto-run"),
    "jmeter": ("approval-required", "performance", "JMeter load tests are not auto-run"),
    "k6": ("approval-required", "performance", "k6 load tests are not auto-run"),
}

# Commands that manage infrastructure are not local tests at all.
_INFRASTRUCTURE_TOOLS = {"aws", "kubectl", "terraform"}

_CATEGORY_MARKERS = (
    ("external-scan", ("owasp", "snyk", "trivy", "secret scan", "sast", "dast", "dependency check", "dependency-check")),
    ("deployment", ("deploy", "destroy", "switch-traffic", "track-deploy", "upload-docs", "docker-build", "terraform", "kubectl", "helm ")),
    ("performance", ("jmeter", "k6", "load-test", "load test", "performance")),
    ("api", ("newman", "postman", "swagger", "openapi", "api-test", "api test", "api ")),
    ("smoke", ("smoke",)),
    ("integration", ("integration", "e2e", "end-to-end")),
)


def _lines(value: Any) -> list[str] | None:
    """Normalize GitLab's string/list command representation."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return value
    return None


def _resolve_cd(statement: str, cwd: Path, root: Path) -> Path | None:
    """Resolve a simple cd command, including GitLab's CI_PROJECT_DIR only."""
    stripped = statement.strip()
    match = re.fullmatch(r"cd\s+(.+?)\s*", stripped)
    if not match:
        return None

    target = match.group(1).strip()

    # GitLab commonly supplies `cd $CI_PROJECT_DIR/app`. Resolve only this
    # explicitly supported variable; do not evaluate the shell. Replace the
    # variable before constructing a Path so Windows drive separators are
    # preserved (shlex with posix=True treats backslashes as escapes).
    target = target.replace("${CI_PROJECT_DIR}", str(root))
    target = target.replace("$CI_PROJECT_DIR", str(root))

    # Permit one simply quoted path, but reject shell expansion/operators.
    if len(target) >= 2 and target[0] == target[-1] and target[0] in {"'", '"'}:
        target = target[1:-1]
    if "$" in target or any(char in target for char in ";&|><`\n\r"):
        return None
    if any(char in target for char in "'\"`"):
        return None

    candidate_path = Path(target)
    candidate = candidate_path if candidate_path.is_absolute() else cwd / candidate_path
    try:
        candidate = candidate.resolve()
        if candidate.is_relative_to(root) and candidate.is_dir():
            return candidate
    except (OSError, RuntimeError):
        pass
    return None


def _is_setup_command(statement: str) -> bool:
    """Identify common dependency installation commands as prerequisites."""
    stripped = statement.strip()
    return any(stripped.startswith(prefix) for prefix in _SETUP_PREFIXES)


def _command(raw: str, cwd: Path, root: Path) -> tuple[list[str], Path] | None:
    """Accept only literal, recognized test-runner commands."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    if "\n" in raw or "\r" in raw or _SHELL_CONTROL.search(raw):
        return None
    # Do not expand arbitrary environment variables in a command.
    if "$" in raw or "`" in raw:
        return None

    try:
        tokens = shlex.split(raw, posix=True)
    except ValueError:
        return None
    if not tokens or tokens[0] not in _SAFE_TOOLS:
        return None

    tool = tokens[0]
    if tool in {"python", "python3"}:
        valid = (
            len(tokens) >= 3
            and tokens[1:3] in (["-m", "unittest"], ["-m", "pytest"])
        ) or (
            len(tokens) >= 6
            and tokens[1:4] == ["-m", "coverage", "run"]
            and "-m" in tokens[4:]
            and any(name in tokens for name in ("unittest", "pytest"))
        )
    elif tool in {"go", "dotnet", "flutter"}:
        valid = len(tokens) >= 2 and tokens[1] == "test"
    elif tool in {"mvn", "gradle"}:
        valid = len(tokens) >= 2 and all(
            token in {"test", "-q", "--quiet"} for token in tokens[1:]
        )
    else:
        valid = len(tokens) >= 3 and tokens[1:3] == ["run", "test"]

    if not valid:
        return None
    try:
        if not cwd.is_relative_to(root):
            return None
    except ValueError:
        return None
    return tokens, cwd


def _external_service_statement(stripped: str) -> tuple[str, str, str, list[str]] | None:
    """Classify a statement that reaches Docker, an external API, or similar.

    Returns (status, category, reason, argv) or None when the statement is a
    plain local command. A multi-line script, a shell chain, or anything using
    variable expansion is never a single local command: only the tool name is
    reported, so no script text or expanded value can be displayed.
    """
    first = stripped.strip().split(maxsplit=1)[0].strip("'\"") if stripped.strip() else ""
    unsafe = (
        "\n" in stripped or "\r" in stripped or "$" in stripped or "`" in stripped
        or bool(_SHELL_CONTROL.search(stripped))
    )
    if unsafe:
        if first in _EXTERNAL_STATEMENT_TOOLS:
            _, category, _ = _EXTERNAL_STATEMENT_TOOLS[first]
            return (
                "unsupported",
                category,
                "Multi-line, chained, or variable-expanded CI script is not a local test command",
                [first],
            )
        if first in _INFRASTRUCTURE_TOOLS:
            return "unsupported", "deployment", f"{first} is not a local test command", []
        return None

    try:
        tokens = shlex.split(stripped, posix=True)
    except ValueError:
        return None
    if not tokens:
        return None
    tool = tokens[0]
    if tool in _EXTERNAL_STATEMENT_TOOLS:
        status, category, reason = _EXTERNAL_STATEMENT_TOOLS[tool]
        return status, category, reason, tokens
    if tool in _INFRASTRUCTURE_TOOLS:
        return "unsupported", "deployment", f"{tool} is not a local test command", []
    if "http://" in stripped or "https://" in stripped:
        return "approval-required", "unknown", "references an external service; not auto-run", tokens
    return None


def _category_hints(job_name: str, statements: list[str], stage: Any) -> str | None:
    """Guess a CI job's category from its name, stage, and script text."""
    text = " ".join([job_name, str(stage or ""), *statements]).lower()
    for category, markers in _CATEGORY_MARKERS:
        if any(marker in text for marker in markers):
            return category
    return None


def _source(filename: str, job: str, stage: Any) -> dict[str, Any]:
    return {"file": filename, "job": job, "stage": stage or "test"}


def _unsupported_job(
    *,
    filename: str,
    job: str,
    stage: Any,
    root: Path,
    reason: str,
    category: str = "unknown",
    argv: list[str] | None = None,
    prerequisites: list[str] | None = None,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "name": f"GitLab CI: {job}",
        "argv": argv if argv is not None else [],
        "cwd": str(root),
        "status": "unsupported",
        "reason": reason,
        "source": _source(filename, job, stage),
        "provenance": "gitlab-ci",
        "category": category,
    }
    if prerequisites:
        entry["prerequisites"] = prerequisites
    return entry


def discover_gitlab_checks(root: Path) -> list[dict[str, Any]]:
    """Discover local test commands without executing any CI commands.

    The reader intentionally does not interpret arbitrary shell syntax, execute
    setup commands, resolve remote includes, or run deployment/lifecycle jobs.
    Every job-like entry is reported: runnable local tests are `planned`,
    everything else is `unsupported`, `blocked`, or `approval-required` with a
    human-readable reason -- nothing is silently dropped.
    """
    root = root.expanduser().resolve()
    output: list[dict[str, Any]] = []

    for filename in _CI_FILES:
        path = root / filename
        if not path.is_file() or path.is_symlink():
            continue
        if path.stat().st_size > _MAX_SIZE:
            output.append(
                {
                    "name": "GitLab CI",
                    "argv": [],
                    "cwd": str(root),
                    "status": "unsupported",
                    "reason": "CI file exceeds read limit",
                    "source": {"file": filename},
                    "provenance": "gitlab-ci",
                    "category": "unknown",
                }
            )
            continue

        try:
            document = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError):
            output.append(
                {
                    "name": "GitLab CI",
                    "argv": [],
                    "cwd": str(root),
                    "status": "unsupported",
                    "reason": "Cannot parse CI file",
                    "source": {"file": filename},
                    "provenance": "gitlab-ci",
                    "category": "unknown",
                }
            )
            continue

        if not isinstance(document, dict):
            continue

        if "include" in document:
            output.append(
                {
                    "name": "GitLab CI includes",
                    "argv": [],
                    "cwd": str(root),
                    "status": "unsupported",
                    "reason": "External includes require resolution",
                    "source": {"file": filename},
                    "provenance": "gitlab-ci",
                    "category": "unknown",
                }
            )

        defaults = document.get("default", {})
        defaults = defaults if isinstance(defaults, dict) else {}

        for job, data in document.items():
            if not isinstance(job, str) or job.startswith(".") or job in _RESERVED:
                continue
            if not isinstance(data, dict):
                continue
            stage = data.get("stage", "test")
            if "script" not in data:
                output.append(
                    _unsupported_job(
                        filename=filename,
                        job=job,
                        stage=stage,
                        root=root,
                        reason="CI job has no script section",
                    )
                )
                continue

            lowered_job = job.lower()
            excluded_job = any(
                marker in lowered_job for marker in _DANGEROUS_JOB
            )
            if excluded_job:
                if "owasp" in lowered_job:
                    category = "external-scan"
                elif any(
                    marker in lowered_job
                    for marker in (
                        "deploy",
                        "destroy",
                        "switch-traffic",
                        "track-deploy",
                        "upload-docs",
                        "docker-build",
                    )
                ):
                    category = "deployment"
                else:
                    category = "unknown"
                output.append(
                    _unsupported_job(
                        filename=filename,
                        job=job,
                        stage=stage,
                        root=root,
                        reason="Deployment, lifecycle, or external scan job is not a local test command",
                        category=category,
                    )
                )
                continue

            if any(key in data for key in ("extends", "parallel", "trigger")):
                output.append(
                    _unsupported_job(
                        filename=filename,
                        job=job,
                        stage=stage,
                        root=root,
                        reason="Dynamic, inherited, or parallel CI job is not resolved",
                    )
                )
                continue

            before = _lines(data.get("before_script", defaults.get("before_script", [])))
            scripts = _lines(data.get("script"))
            after = _lines(data.get("after_script", defaults.get("after_script", [])))
            if before is None or scripts is None or after is None:
                output.append(
                    _unsupported_job(
                        filename=filename,
                        job=job,
                        stage=stage,
                        root=root,
                        reason="Nonliteral CI command list",
                    )
                )
                continue

            cwd = root
            prerequisites: list[str] = []
            planned_for_job: list[tuple[list[str], Path, list[str]]] = []
            approval_needed: tuple[str, str, str, list[str]] | None = None
            unsupported_reason: str | None = None
            has_non_setup_statement = False

            # after_script is intentionally not used to discover test commands.
            for statement in before + scripts:
                stripped = statement.strip()
                if not stripped:
                    continue

                if stripped.startswith("cd "):
                    resolved_cwd = _resolve_cd(stripped, cwd, root)
                    if resolved_cwd is None:
                        unsupported_reason = (
                            "Working directory uses unsupported or out-of-repository path"
                        )
                        break
                    cwd = resolved_cwd
                    continue

                selected = _command(stripped, cwd, root)
                if selected is not None:
                    if approval_needed is None:
                        argv, workdir = selected
                        planned_for_job.append((argv, workdir, prerequisites.copy()))
                    continue

                # Dependency installation is metadata for the plan, never an
                # automatically executable command.
                if _is_setup_command(stripped):
                    prerequisites.append(stripped)
                    continue

                # Coverage report is a post-test report, not another test run.
                if re.match(r"^(python|python3)\s+-m\s+coverage\s+report(?:\s|$)", stripped):
                    continue

                flagged = _external_service_statement(stripped)
                if flagged is not None and approval_needed is None:
                    # A job that reaches Docker or an external service is
                    # classified but not auto-run.
                    approval_needed = flagged
                    continue

                # Other simple single-line statements are prerequisites only.
                if "\n" not in stripped and "\r" not in stripped and not _TEST_WORDS.search(stripped):
                    prerequisites.append(stripped)
                    has_non_setup_statement = True

            if unsupported_reason:
                output.append(
                    _unsupported_job(
                        filename=filename,
                        job=job,
                        stage=stage,
                        root=root,
                        reason=unsupported_reason,
                    )
                )
                continue

            if approval_needed is not None:
                status, category, reason, argv = approval_needed
                # Mark the step blocked when its required executable is missing
                # from the local environment.
                if status == "approval-required" and argv:
                    tool = argv[0]
                    if shutil.which(tool) is None:
                        status = "blocked"
                        reason = f"Executable unavailable: {tool} ({reason})"
                entry: dict[str, Any] = {
                    "name": f"GitLab CI: {job}",
                    "argv": argv,
                    "cwd": str(cwd),
                    "status": status,
                    "reason": reason,
                    "source": _source(filename, job, stage),
                    "provenance": "gitlab-ci",
                    "category": category,
                }
                if prerequisites:
                    entry["prerequisites"] = prerequisites
                output.append(entry)
                if len(output) >= _MAX_COMMANDS:
                    return redact_data(output)
                continue

            if planned_for_job:
                category = _category_hints(job, before + scripts, stage) or "local-unit"
                for argv, workdir, job_prerequisites in planned_for_job:
                    output.append(
                        {
                            "name": f"GitLab CI: {job}",
                            "argv": argv,
                            "cwd": str(workdir),
                            "status": "planned",
                            "category": category,
                            "source": _source(filename, job, stage),
                            "provenance": "gitlab-ci",
                            "run_policy": "explicit-opt-in",
                            "prerequisites": job_prerequisites,
                        }
                    )
                    if len(output) >= _MAX_COMMANDS:
                        return redact_data(output)
                continue

            # No runnable local command was discovered in this job.
            if prerequisites and not has_non_setup_statement:
                category = "setup"
                reason = "Dependency installation job; not executed as a test"
            else:
                category = _category_hints(job, before + scripts, stage) or "unknown"
                reason = "No supported local test command was found in this job"
            output.append(
                _unsupported_job(
                    filename=filename,
                    job=job,
                    stage=stage,
                    root=root,
                    reason=reason,
                    category=category,
                    prerequisites=prerequisites or None,
                )
            )

            if len(output) >= _MAX_COMMANDS:
                return redact_data(output)

    return redact_data(output)
