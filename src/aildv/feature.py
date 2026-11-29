"""Deterministic feature impact analysis (v0.2.0, M3).

Given a free-text feature request, AILDV reports the repository evidence that
is likely affected: components, source files, tests, configuration, API
definitions, docs, contracts to preserve, and local verification commands.

The analysis is heuristic (path/keyword/manifest matching over already
inspected metadata). It performs no network access, makes no LLM calls, and
never invents requirements: anything that cannot be determined from repository
evidence is listed explicitly under ``unknowns``.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from aildv.inspector import RepositoryInfo
from aildv.verification import verification_plan

# Words that carry no locating signal in a feature request.
_STOPWORDS = {
    "the", "a", "an", "to", "of", "for", "and", "or", "in", "on", "with",
    "add", "adds", "added", "implement", "implements", "support", "supports",
    "feature", "features", "new", "existing", "should", "must", "when",
    "that", "this", "into", "from", "by", "as", "at", "be", "is", "are",
    "please", "make", "allow", "allows", "enable", "enables", "use", "using",
}

_TOKEN = re.compile(r"[a-z0-9]+")

_SOURCE_LABELS = (
    "Go source",
    "Java source",
    ".NET source",
    "Python source",
    "JavaScript source",
    "TypeScript source",
    "Dart source",
)

_TEST_ROLES = {
    "tests",
    "unit-tests",
    "integration-tests",
    "functional-tests",
    "smoke-tests",
    "e2e-tests",
    "performance-tests",
}

_CONFIG_LABELS = (
    "Go modules",
    "Maven",
    "Gradle",
    ".NET SDK",
    "npm ecosystem",
    "Python packaging",
    "Flutter/Pub",
)

_MAX_FILES = 40
_MAX_COMPONENTS = 20
_MAX_CONTEXT_FILES = 25


def _tokens(text: str) -> set[str]:
    """Lowercase word tokens, minus stopwords and very short fragments."""
    return {
        token
        for token in _TOKEN.findall(text.lower())
        if len(token) >= 3 and token not in _STOPWORDS
    }


def _path_tokens(relative: str) -> set[str]:
    """Split a repository-relative path into lowercase word tokens."""
    return _tokens(relative.replace("/", " ").replace("\\", " ").replace(".", " "))


def _score(tokens: set[str], *texts: str) -> set[str]:
    """Return the request tokens that appear in any of the given texts."""
    if not tokens:
        return set()
    haystack = " ".join(texts).lower()
    return {token for token in tokens if token in haystack}


def _rank(
    tokens: set[str],
    candidates: list[tuple[str, str]],
) -> list[tuple[str, set[str]]]:
    """Rank (path, text) candidates by matched-token count, then path.

    Deterministic: ties break on the path so repeated runs are identical.
    """
    scored: list[tuple[int, str, set[str]]] = []
    for path, text in candidates:
        matched = _score(tokens, path, text)
        scored.append((-len(matched), path, matched))
    scored.sort(key=lambda item: (item[0], item[1]))
    return [(path, matched) for _, path, matched in scored if matched]


def _collect_files(
    info: RepositoryInfo, classification: dict[str, Any]
) -> dict[str, list[str]]:
    """Group known repository files by role using inspected metadata only."""
    source: list[str] = []
    for label in _SOURCE_LABELS:
        source.extend(info.matched_files.get(label, []))

    tests: list[str] = []
    docs: list[str] = []
    for component in classification.get("components", []):
        if component["role"] in _TEST_ROLES:
            tests.extend(component.get("evidence", []))
        elif component["role"] == "documentation":
            docs.extend(component.get("evidence", []))

    config: list[str] = []
    for label in _CONFIG_LABELS:
        config.extend(info.matched_files.get(label, []))

    api = list(info.matched_files.get("OpenAPI", []))

    return {
        "source": sorted(set(source)),
        "tests": sorted(set(tests)),
        "docs": sorted(set(docs)),
        "config": sorted(set(config)),
        "api": sorted(set(api)),
    }


def _verification_steps(
    root: Path,
    info: RepositoryInfo,
    projects: list[dict[str, Any]],
    package_config: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Local verification commands relevant to the repository, not executed."""
    return [
        {
            "name": step["name"],
            "argv": step["argv"],
            "cwd": step["cwd"],
            "status": step["status"],
            "category": step.get("category", "local-unit"),
        }
        for step in verification_plan(root, info, projects, package_config)
    ]


def _likely_components(
    tokens: set[str],
    classification: dict[str, Any],
) -> tuple[list[dict[str, Any]], bool]:
    """Rank components by request-keyword overlap with path/role/language."""
    candidates = []
    for component in classification.get("components", []):
        text = " ".join(
            [component["path"], component["role"], *component.get("languages", [])]
        )
        candidates.append((component["path"], text, component))
    ranked = _rank(tokens, [(path, text) for path, text, _ in candidates])
    matched_paths = {path for path, _ in ranked}
    result = []
    for path, matched in ranked[:_MAX_COMPONENTS]:
        component = next(c for p, _, c in candidates if p == path)
        result.append(
            {
                "path": path,
                "role": component["role"],
                "languages": component.get("languages", []),
                "matched_keywords": sorted(matched),
            }
        )
    return result, not matched_paths


def feature_plan(
    root: Path,
    request: str,
    info: RepositoryInfo,
    projects: list[dict[str, Any]],
    classification: dict[str, Any],
    package_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Produce a structured, deterministic impact report for a request."""
    tokens = _tokens(request)
    files = _collect_files(info, classification)

    ranked_source = _rank(tokens, [(path, path) for path in files["source"]])
    ranked_tests = _rank(tokens, [(path, path) for path in files["tests"]])
    ranked_config = _rank(tokens, [(path, path) for path in files["config"]])
    ranked_docs = _rank(tokens, [(path, path) for path in files["docs"]])

    components, components_unmatched = _likely_components(tokens, classification)

    primary = classification.get("primary_project")
    api_definitions = files["api"]
    contracts = list(api_definitions)
    if primary:
        contracts.append(f"primary project manifest: {primary['path']}")

    unknowns: list[str] = [
        (
            "Requirements are inferred from the request text and repository names "
            "only; confirm intent with the requester before implementing."
        )
    ]
    if not tokens:
        unknowns.append("The request had no locating keywords; the file lists are unranked.")
    if not ranked_source and files["source"]:
        unknowns.append("No source file name matched the request keywords.")
    if components_unmatched:
        unknowns.append("No component name matched the request keywords.")
    if not api_definitions:
        unknowns.append("No OpenAPI/Swagger definition was detected; API contracts are unconfirmed.")
    if primary is None:
        unknowns.append("The primary project is ambiguous; the impact scope may be incomplete.")
    if not files["tests"]:
        unknowns.append("No test files were detected for this repository.")
    if info.truncated:
        unknowns.append("Repository scan was truncated; results may be incomplete.")

    return {
        "request": request,
        "repository": str(root),
        "likely_components": components,
        "relevant_source_files": [path for path, _ in ranked_source[:_MAX_FILES]],
        "tests": [path for path, _ in ranked_tests[:_MAX_FILES]],
        "config": [path for path, _ in ranked_config[:_MAX_FILES]],
        "api_definitions": api_definitions,
        "docs": [path for path, _ in ranked_docs[:_MAX_FILES]],
        "contracts_to_preserve": contracts,
        "verification_commands": _verification_steps(root, info, projects, package_config),
        "unknowns": unknowns,
    }


def feature_context(
    root: Path,
    request: str,
    info: RepositoryInfo,
    projects: list[dict[str, Any]],
    classification: dict[str, Any],
    package_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Emit a small, focused, deterministic context bundle for an agent."""
    plan = feature_plan(root, request, info, projects, classification, package_config)
    read_first: list[str] = []
    for path in (
        plan["relevant_source_files"]
        + plan["tests"]
        + plan["config"]
        + plan["api_definitions"]
    ):
        if path not in read_first:
            read_first.append(path)
        if len(read_first) >= _MAX_CONTEXT_FILES:
            break
    return {
        "request": request,
        "read_first": read_first,
        "likely_components": plan["likely_components"],
        "verification_commands": plan["verification_commands"],
        "notes": plan["unknowns"],
    }