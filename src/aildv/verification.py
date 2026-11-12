"""Discover conservative verification commands; execute only with explicit opt-in."""

import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from aildv.inspector import RepositoryInfo


def verification_plan(
    root: Path, info: RepositoryInfo, projects: list[dict[str, Any]],
    package_config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Derive test commands from existing manifests, files and declared scripts."""
    steps: list[dict[str, Any]] = []

    def add(name: str, argv: list[str], cwd: Path | None = None) -> None:
        workdir = cwd or root
        key = (tuple(argv), str(workdir))
        if not any((tuple(step["argv"]), step["cwd"]) == key for step in steps):
            steps.append({"name": name, "argv": argv, "cwd": str(workdir), "status": "planned"})

    if "Go tests" in info.test_tools and (root / "go.mod").is_file():
        add("Go tests", ["go", "test", "./..."])

    if "Flutter tests" in info.test_tools and (root / "pubspec.yaml").is_file():
        add("Flutter tests", ["flutter", "test"])

    if "pytest" in info.test_tools and (
        (root / "pyproject.toml").is_file() or (root / "pytest.ini").is_file()
    ):
        add("Python tests", ["python", "-m", "pytest", "-q"])

    if package_config and (root / "package.json").is_file():
        scripts = package_config.get("scripts", {})
        manager = str(package_config.get("package_manager") or "npm").split("@")[0]
        if manager in {"npm", "pnpm", "yarn", "bun"}:
            for name in ("test", "lint", "typecheck"):
                if name in scripts:
                    if manager == "npm":
                        cmd = ["npm", "run", name]
                    else:
                        cmd = [manager, "run", name]
                    add(f"JavaScript {name}", cmd)

    for group in projects:
        if group.get("language") == ".NET":
            for detail in group.get("project_details", []):
                if detail.get("is_test_project"):
                    path = root / detail["path"]
                    if path.is_file():
                        add(".NET tests", ["dotnet", "test", str(path)])
        elif group.get("language") == "Java":
            if (root / "pom.xml").is_file() and "Java tests" in info.test_tools:
                wrapper = root / ("mvnw.cmd" if sys.platform == "win32" else "mvnw")
                add("Maven tests", [str(wrapper), "test"] if wrapper.is_file() else ["mvn", "test"])
            elif any((root / file).is_file() for file in ("build.gradle", "build.gradle.kts")) and "Java tests" in info.test_tools:
                wrapper = root / ("gradlew.bat" if sys.platform == "win32" else "gradlew")
                add("Gradle tests", [str(wrapper), "test"] if wrapper.is_file() else ["gradle", "test"])

    return steps


def execute_plan(steps: list[dict[str, Any]], timeout: int = 300) -> list[dict[str, Any]]:
    """Run explicit verification steps as argv, never through a shell."""
    results = []
    for step in steps:
        result = dict(step)
        argv = step["argv"]
        executable = argv[0]
        if not (Path(executable).is_file() or shutil.which(executable)):
            result.update(status="skipped", reason=f"Executable unavailable: {executable}")
            results.append(result)
            continue
        started = time.monotonic()
        try:
            completed = subprocess.run(
                argv, cwd=step["cwd"], capture_output=True, text=True,
                timeout=timeout, shell=False, check=False, errors="replace",
            )
            result.update(
                status="passed" if completed.returncode == 0 else "failed",
                exit_code=completed.returncode,
                duration_seconds=round(time.monotonic() - started, 2),
                output=(completed.stdout + completed.stderr)[-6000:],
            )
        except subprocess.TimeoutExpired:
            result.update(status="timed-out", duration_seconds=timeout)
        except OSError as exc:
            result.update(status="failed", reason=str(exc))
        results.append(result)
    return results
