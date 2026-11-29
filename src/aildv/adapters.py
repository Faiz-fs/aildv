"""Adapter interfaces and registries (v0.8.0).

Three extension points, each a small protocol with a registry:

- ``FrameworkDetector`` — recognizes a language/framework from repository files.
- ``CIProvider`` — discovers local verification steps in a CI configuration.
- ``VerificationAdapter`` — proposes local test commands for a project type.

Adding an adapter means implementing the protocol and appending it to the
matching registry (``FRAMEWORK_DETECTORS``, ``CI_PROVIDERS``,
``VERIFICATION_ADAPTERS``). See ``docs/EXTENDING.md`` for a worked example and
the tests each adapter needs. The interfaces are deliberately no more abstract
than the concrete adapters below require.
"""

from __future__ import annotations

import sys
from pathlib import Path, PurePosixPath
from typing import Any, ClassVar, Protocol, runtime_checkable

from aildv.ci_reader import discover_gitlab_checks
from aildv.inspector import RepositoryInfo

# --------------------------------------------------------------------------- #
# Framework detection
# --------------------------------------------------------------------------- #


@runtime_checkable
class FrameworkDetector(Protocol):
    """Recognize a language/framework from repository files."""

    name: str

    def detect(self, root: Path, info: RepositoryInfo) -> list[str]:
        """Return the framework labels this repository declares."""
        ...


class ManifestFrameworkDetector:
    """Report languages whose manifest files the inspector already matched."""

    name = "manifest"

    _MANIFESTS: ClassVar[dict[str, Any]] = {
        "Go": "go.mod",
        "Java": ("pom.xml", "build.gradle", "build.gradle.kts"),
        "Python": ("pyproject.toml", "requirements.txt"),
        "Node.js": "package.json",
        "Flutter/Dart": "pubspec.yaml",
    }

    def detect(self, root: Path, info: RepositoryInfo) -> list[str]:
        found = []
        for language, manifests in self._MANIFESTS.items():
            names = (manifests,) if isinstance(manifests, str) else manifests
            if any((root / name).is_file() for name in names):
                found.append(language)
        return found


FRAMEWORK_DETECTORS: list[FrameworkDetector] = [ManifestFrameworkDetector()]


def detect_frameworks(root: Path, info: RepositoryInfo) -> list[str]:
    """Run every registered framework detector and merge the results."""
    found: set[str] = set()
    for detector in FRAMEWORK_DETECTORS:
        found.update(detector.detect(root, info))
    return sorted(found)


# --------------------------------------------------------------------------- #
# CI providers
# --------------------------------------------------------------------------- #


@runtime_checkable
class CIProvider(Protocol):
    """Discover local verification steps in one CI configuration format."""

    name: str

    def files(self) -> tuple[str, ...]:
        """Return the CI file names this provider understands."""
        ...

    def discover(self, root: Path) -> list[dict[str, Any]]:
        """Return plan steps (never executing CI configuration)."""
        ...


class GitLabCIProvider:
    """GitLab CI discovery (wraps :func:`aildv.ci_reader.discover_gitlab_checks`)."""

    name = "gitlab"

    def files(self) -> tuple[str, ...]:
        return (".gitlab-ci.yml", ".gitlab-ci.yaml")

    def discover(self, root: Path) -> list[dict[str, Any]]:
        return discover_gitlab_checks(root)


CI_PROVIDERS: list[CIProvider] = [GitLabCIProvider()]


def discover_ci_checks(root: Path) -> list[dict[str, Any]]:
    """Run every registered CI provider and merge the discovered steps."""
    steps: list[dict[str, Any]] = []
    for provider in CI_PROVIDERS:
        steps.extend(provider.discover(root))
    return steps


# --------------------------------------------------------------------------- #
# Verification adapters
# --------------------------------------------------------------------------- #


@runtime_checkable
class VerificationAdapter(Protocol):
    """Propose local test commands for one project type."""

    name: str

    def plan(
        self,
        root: Path,
        info: RepositoryInfo,
        projects: list[dict[str, Any]],
        package_config: dict[str, Any] | None,
    ) -> list[dict[str, Any]]:
        """Return planned steps; the caller deduplicates them."""
        ...


def _step(name: str, argv: list[str], cwd: Path) -> dict[str, Any]:
    return {"name": name, "argv": argv, "cwd": str(cwd), "status": "planned", "category": "local-unit"}


class GoAdapter:
    name = "go"

    def plan(self, root, info, projects, package_config):
        if "Go tests" in info.test_tools and (root / "go.mod").is_file():
            return [_step("Go tests", ["go", "test", "./..."], root)]
        return []


class FlutterAdapter:
    name = "flutter"

    def plan(self, root, info, projects, package_config):
        if "Flutter tests" in info.test_tools and (root / "pubspec.yaml").is_file():
            return [_step("Flutter tests", ["flutter", "test"], root)]
        return []


class PytestAdapter:
    name = "pytest"

    def plan(self, root, info, projects, package_config):
        if "pytest" in info.test_tools and (
            (root / "pyproject.toml").is_file() or (root / "pytest.ini").is_file()
        ):
            return [_step("Python tests", ["python", "-m", "pytest", "-q"], root)]
        return []


class NpmAdapter:
    name = "npm"

    def plan(self, root, info, projects, package_config):
        if not (package_config and (root / "package.json").is_file()):
            return []
        scripts = package_config.get("scripts", {})
        manager = str(package_config.get("package_manager") or "npm").split("@")[0]
        if manager not in {"npm", "pnpm", "yarn", "bun"}:
            return []
        steps = []
        for name in ("test", "lint", "typecheck"):
            if name in scripts:
                command = ["npm", "run", name] if manager == "npm" else [manager, "run", name]
                steps.append(_step(f"JavaScript {name}", command, root))
        return steps


class DotNetAdapter:
    name = "dotnet"

    def plan(self, root, info, projects, package_config):
        steps = []
        for group in projects:
            if group.get("language") != ".NET":
                continue
            for detail in group.get("project_details", []):
                if detail.get("is_test_project"):
                    path = root / detail["path"]
                    if path.is_file():
                        steps.append(_step(".NET tests", ["dotnet", "test", str(path)], root))
        return steps


class JavaAdapter:
    name = "java"

    def plan(self, root, info, projects, package_config):
        """Plan Maven/Gradle tests for every build root, including nested ones."""
        if "Java tests" not in info.test_tools:
            return []
        steps = []
        for path in info.matched_files.get("Maven", []):
            if PurePosixPath(path).name != "pom.xml":
                continue
            build_root = root / PurePosixPath(path).parent
            wrapper = build_root / ("mvnw.cmd" if sys.platform == "win32" else "mvnw")
            argv = [str(wrapper), "test"] if wrapper.is_file() else ["mvn", "test"]
            steps.append(_step("Maven tests", argv, build_root))
        for path in info.matched_files.get("Gradle", []):
            if PurePosixPath(path).name not in ("build.gradle", "build.gradle.kts"):
                continue
            build_root = root / PurePosixPath(path).parent
            wrapper = build_root / ("gradlew.bat" if sys.platform == "win32" else "gradlew")
            argv = [str(wrapper), "test"] if wrapper.is_file() else ["gradle", "test"]
            steps.append(_step("Gradle tests", argv, build_root))
        return steps


# Order is preserved so plan output stays stable.
VERIFICATION_ADAPTERS: list[VerificationAdapter] = [
    GoAdapter(),
    FlutterAdapter(),
    PytestAdapter(),
    NpmAdapter(),
    DotNetAdapter(),
    JavaAdapter(),
]


def plan_verification(
    root: Path,
    info: RepositoryInfo,
    projects: list[dict[str, Any]],
    package_config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Merge every verification adapter's steps, then CI-discovered steps."""
    steps: list[dict[str, Any]] = []

    def add(step: dict[str, Any]) -> None:
        key = (tuple(step["argv"]), step["cwd"])
        if not any((tuple(existing["argv"]), existing["cwd"]) == key for existing in steps):
            steps.append(step)

    for adapter in VERIFICATION_ADAPTERS:
        for step in adapter.plan(root, info, projects, package_config):
            add(step)

    for candidate in discover_ci_checks(root):
        if candidate["status"] != "planned":
            steps.append(candidate)
            continue
        add(candidate)
    return steps