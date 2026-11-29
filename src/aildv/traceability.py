"""Docs impact, traceability, completion report, and local history (v0.7.0).

Links a requirement to the files it touches and to the evidence AILDV actually
observed. The completion report keeps observed evidence (AILDV executed it)
strictly separate from claimed evidence (an agent said so). Local history is a
small, redacted record of runs kept in the repository.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aildv.inspector import RepositoryInfo

HISTORY_DIR = ".aildv"
HISTORY_FILE = ".aildv/history.json"
_MAX_HISTORY = 50
_MAX_DOC_BYTES = 256_000


def _read_text(path: Path) -> str | None:
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > _MAX_DOC_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except (OSError, UnicodeError):
        return None


def _doc_files(root: Path, classification: dict[str, Any]) -> list[str]:
    """Collect documentation files: root markdown, docs/, and detected docs."""
    docs: set[str] = set()
    for entry in sorted(root.glob("*.md")):
        if entry.is_file() and not entry.is_symlink():
            docs.add(entry.name)
    docs_root = root / "docs"
    if docs_root.is_dir():
        for entry in sorted(docs_root.rglob("*.md")):
            if entry.is_file() and not entry.is_symlink():
                docs.add(entry.relative_to(root).as_posix())
    for component in classification.get("components", []):
        if component["role"] == "documentation":
            docs.update(component.get("evidence", []))
    return sorted(docs)


def doc_impact(
    root: Path, classification: dict[str, Any], files: list[str]
) -> list[dict[str, Any]]:
    """Suggest docs that reference the affected files and may need updates."""
    impacts: list[dict[str, Any]] = []
    for doc in _doc_files(root, classification):
        text = _read_text(root / doc)
        if text is None:
            continue
        lowered = text.lower()
        related = []
        for path in files:
            stem = Path(path).stem.lower()
            parent = Path(path).parent.name.lower()
            if (stem and stem in lowered) or (parent and parent in lowered):
                related.append(path)
        if related:
            impacts.append(
                {
                    "doc": doc,
                    "related_files": sorted(set(related)),
                    "suggestion": (
                        f"Review and update `{doc}`; it references "
                        f"{len(set(related))} affected file(s)."
                    ),
                }
            )
    return impacts


def traceability(
    root: Path,
    request: str,
    plan: dict[str, Any],
    classification: dict[str, Any],
    results: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a requirement -> files -> evidence chain for a feature request."""
    files = list(plan.get("relevant_source_files", []))
    steps = results.get("steps", []) if isinstance(results, dict) else []
    observed = [
        {
            "name": step.get("name"),
            "status": step.get("status"),
            "category": step.get("category"),
            "exit_code": step.get("exit_code"),
        }
        for step in steps
    ]
    return {
        "requirement": request,
        "files": files,
        "tests": list(plan.get("tests", [])),
        "evidence": {
            "commands": plan.get("verification_commands", []),
            "observed": observed,
        },
        "doc_impact": doc_impact(root, classification, files + list(plan.get("tests", []))),
        "unknowns": list(plan.get("unknowns", [])),
    }


def completion_report(
    trace: dict[str, Any], claims: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Report completion, separating observed evidence from agent claims."""
    observed = trace.get("evidence", {}).get("observed", [])
    executed = [item for item in observed if item.get("status") in {"passed", "failed", "timed-out"}]
    failed = [item for item in executed if item.get("status") != "passed"]
    if executed and not failed:
        status = "verified"
    elif failed:
        status = "failing"
    else:
        status = "not-verified"
    return {
        "requirement": trace.get("requirement"),
        "status": status,
        "observed_evidence": observed,
        "claimed_evidence": list(claims or []),
        "files": trace.get("files", []),
        "unknowns": trace.get("unknowns", []),
        "note": (
            "Observed evidence was produced by AILDV executing commands. "
            "Claimed evidence is an agent's statement and is not verification."
        ),
    }


def record_history(root: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """Append a compact, redacted record of a run to local history."""
    root = root.expanduser().resolve()
    steps = payload.get("steps", []) if isinstance(payload, dict) else []
    record = {
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
        "executed": bool(payload.get("executed")),
        "steps": [
            {
                "name": step.get("name"),
                "status": step.get("status"),
                "category": step.get("category"),
                "failure_kind": step.get("failure_kind"),
            }
            for step in steps
        ],
    }
    path = root / HISTORY_FILE
    history = read_history(root)
    history.append(record)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history[-_MAX_HISTORY:], indent=2), encoding="utf-8")
    return record


def read_history(root: Path) -> list[dict[str, Any]]:
    """Read local run history; missing or malformed history is empty."""
    path = root.expanduser().resolve() / HISTORY_FILE
    try:
        if path.is_symlink() or not path.is_file():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def discover_docs(root: Path, info: RepositoryInfo, classification: dict[str, Any]) -> dict[str, Any]:
    """Report documentation files and whether each is referenced by code."""
    return {"docs": _doc_files(root, classification)}