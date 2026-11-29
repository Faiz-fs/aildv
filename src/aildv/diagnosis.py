"""Failure diagnosis and recovery planning (v0.4.0 classifier; v0.6.0 analysis).

Parses captured command output to classify a failure, extract the failing
tests and files, group them by component, propose a targeted re-run followed
by the full relevant suite, and detect retry loops. AILDV never rewrites
application code: it only reports and proposes commands.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import PurePosixPath
from typing import Any

# Ordered: the first matching group wins.
_INFRASTRUCTURE = (
    "connection refused", "econnrefused", "could not connect", "cannot connect",
    "connectionerror", "connection reset", "unknownhost", "name or service not known",
    "no such host", "dial tcp", "connection timed out", "connect timed out",
    "cannot connect to the docker daemon", "is the docker daemon running",
    "service unavailable", "temporary failure in name resolution",
)
_ENVIRONMENT = (
    "permission denied", "eacces", "enoent", "no such file or directory",
    "command not found", "is not recognized as an internal or external command",
    "environment variable", "not set", "missing required", "importerror",
    "modulenotfounderror",
)
_BUILD = (
    "compilation error", "syntaxerror", "cannot find module", "module not found",
    "no module named", "build failed", "npm err!", "error ts", "linker error",
)
_API = (
    "http 4", "http 5", "404 not found", "500 internal", "status code",
    "response code", "unexpected status", "contract",
)
_INTEGRATION = (
    "assertionerror", "expected status", "assert", "expected ",
)

_FAILED_PATTERNS = (
    re.compile(r"(?m)^(?:FAILED|ERROR)\s+(\S+)"),          # pytest
    re.compile(r"(?m)^(?:FAIL|ERROR):\s+(\S+)"),           # unittest
    re.compile(r"(?m)^---\s+FAIL:\s+(\S+)"),               # go
    re.compile(r"(?m)^\s*Failed\s+([\w.]+)"),              # dotnet
)
_FILE_PATTERN = re.compile(
    r"(?m)([\w./\\-]+\.(?:py|go|java|cs|fs|ts|tsx|js|jsx|dart|rb|rs|kt|sql))(?::(\d+))?"
)
_CAUSE_PATTERN = re.compile(
    r"([A-Za-z_][\w.]*(?:Error|Exception|Failure|Timeout))(?::\s*([^\n]{0,160}))?"
)


def classify_failure(output: str) -> str:
    """Return one of infrastructure/environment/build/api/integration/test/unknown."""
    if not isinstance(output, str) or not output.strip():
        return "unknown"
    lowered = output.lower()
    for kind, markers in (
        ("infrastructure", _INFRASTRUCTURE),
        ("environment", _ENVIRONMENT),
        ("build", _BUILD),
        ("api", _API),
        ("integration", _INTEGRATION),
    ):
        if any(marker in lowered for marker in markers):
            return kind
    return "test"


def _normalize(path: str) -> str:
    return path.replace("\\", "/").lstrip("./")


def analyze_failure(output: str, argv: list[str] | None = None) -> dict[str, Any]:
    """Extract a structured diagnosis from captured failure output."""
    text = output if isinstance(output, str) else ""
    failing: list[str] = []
    for pattern in _FAILED_PATTERNS:
        for match in pattern.finditer(text):
            name = match.group(1)
            if name not in failing:
                failing.append(name)

    files: list[str] = []
    for match in _FILE_PATTERN.finditer(text):
        relative = _normalize(match.group(1))
        if relative not in files:
            files.append(relative)

    cause = None
    cause_match = _CAUSE_PATTERN.search(text)
    if cause_match:
        detail = (cause_match.group(2) or "").strip()
        cause = f"{cause_match.group(1)}: {detail}" if detail else cause_match.group(1)

    groups: dict[str, list[str]] = {}
    for name in failing:
        component = PurePosixPath(_normalize(name.split("::")[0])).parent.as_posix()
        groups.setdefault(component, []).append(name)

    kind = classify_failure(text)
    signature = hashlib.sha1(
        f"{kind}|{cause or ''}|{'|'.join(sorted(failing))}".encode()
    ).hexdigest()[:12]

    return {
        "kind": kind,
        "cause": cause,
        "failing_tests": failing,
        "files": files[:50],
        "groups": {key: sorted(value) for key, value in sorted(groups.items())},
        "signature": signature,
    }


def recovery_plan(analysis: dict[str, Any], argv: list[str]) -> dict[str, Any]:
    """Propose a targeted re-run, then the full relevant suite.

    AILDV never edits application code; these commands are proposals only.
    """
    targeted: list[list[str]] = []
    for path in analysis.get("files", []):
        if len(argv) >= 3 and argv[1:3] == ["-m", "pytest"]:
            targeted.append([argv[0], "-m", "pytest", "-q", path])
        elif argv[:2] == ["go", "test"]:
            directory = PurePosixPath(path).parent.as_posix()
            targeted.append(["go", "test", f"./{directory}/..."])
        elif argv[:2] == ["dotnet", "test"]:
            targeted.append([*argv, "--filter", f"FullyQualifiedName~{PurePosixPath(path).stem}"])
    seen: list[list[str]] = []
    for command in targeted:
        if command not in seen:
            seen.append(command)
    return {
        "targeted": seen[:10],
        "full": list(argv),
        "note": "Proposals only; AILDV never rewrites application code.",
    }


def detect_retry_loop(signatures: list[str]) -> bool:
    """True when the same failure signature repeats (a retry loop)."""
    return any(
        signatures[index] == signatures[index - 1]
        for index in range(1, len(signatures))
    )


def diagnose_results(payload: dict[str, Any]) -> dict[str, Any]:
    """Diagnose a saved verification-results payload (from verify --json)."""
    steps = payload.get("steps", []) if isinstance(payload, dict) else []
    failures = []
    signatures = []
    for step in steps:
        if not isinstance(step, dict) or step.get("status") != "failed":
            continue
        analysis = analyze_failure(step.get("output", ""), step.get("argv"))
        analysis["name"] = step.get("name")
        analysis["argv"] = step.get("argv", [])
        analysis["recovery"] = recovery_plan(analysis, step.get("argv", []))
        failures.append(analysis)
        signatures.append(analysis["signature"])

    grouped: dict[str, list[str]] = {}
    for failure in failures:
        for component, tests in failure["groups"].items():
            grouped.setdefault(component, []).extend(tests)

    return {
        "failures": failures,
        "grouped_by_component": {key: sorted(set(value)) for key, value in sorted(grouped.items())},
        "retry_loop_detected": detect_retry_loop(signatures),
        "evidence_preserved": True,
        "note": "Original failure output is preserved in the results file.",
    }