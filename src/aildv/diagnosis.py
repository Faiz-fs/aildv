"""Failure classification (v0.4.0; expanded in v0.6.0).

Classifies captured command output so an infrastructure problem (a service is
down, a port is refused) is never reported as a test failure. This is a
best-effort text heuristic over already-redacted output; it never rewrites
application code and never invents a cause it cannot see evidence for.
"""

from __future__ import annotations

# Ordered: the first matching group wins.
_INFRASTRUCTURE = (
    "connection refused", "econnrefused", "could not connect", "cannot connect",
    "connectionerror", "connection reset", "unknownhost", "name or service not known",
    "no such host", "dial tcp", "connection timed out", "connect timed out",
    "cannot connect to the docker daemon", "is the docker daemon running",
    "service unavailable", "temporary failure in name resolution",
)
_INTEGRATION = (
    "assertionerror", "expected status", "status code", "response code",
    "http 4", "http 5", "404 not found", "500 internal", "contract",
)
_BUILD = (
    "compilation error", "syntaxerror", "cannot find module", "module not found",
    "no module named", "build failed", "npm err!", "error ts", "linker error",
)


def classify_failure(output: str) -> str:
    """Return one of infrastructure/integration/build/test/unknown."""
    if not isinstance(output, str) or not output.strip():
        return "unknown"
    lowered = output.lower()
    for marker in _INFRASTRUCTURE:
        if marker in lowered:
            return "infrastructure"
    for marker in _BUILD:
        if marker in lowered:
            return "build"
    for marker in _INTEGRATION:
        if marker in lowered:
            return "integration"
    return "test"