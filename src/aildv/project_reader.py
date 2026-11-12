
"""Read project metadata from supported language manifests."""

import os
import re
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

from aildv.inspector import IGNORED_DIRS

MAX_MANIFEST_BYTES = 1_000_000

PYTHON_MANIFEST_NAMES = {
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "Pipfile",
}

PYTHON_DEPENDENCY_NAMES = {
    "requirements.txt",
    "Pipfile",
    "setup.cfg",
    "setup.py",
    "pyproject.toml",
}


def _read_text(path: Path) -> str | None:
    """Read a small, regular file without following symlinks."""
    if not path.is_file() or path.is_symlink():
        return None

    try:
        if path.stat().st_size > MAX_MANIFEST_BYTES:
            return None

        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return None


def _walk_repository(root: Path):
    """Walk repository directories without following symlinks."""
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(
            name
            for name in dirs
            if name not in IGNORED_DIRS
            and not (Path(current) / name).is_symlink()
        )

        yield Path(current), sorted(files)


def read_go(root: Path) -> dict | None:
    """Read Go module information."""
    text = _read_text(root / "go.mod")

    if text is None:
        return None

    module = re.search(r"(?m)^\s*module\s+(\S+)", text)
    version = re.search(r"(?m)^\s*go\s+(\S+)", text)

    return {
        "language": "Go",
        "module": module.group(1) if module else None,
        "version": version.group(1) if version else None,
        "build_command": "go build ./...",
        "test_command": "go test ./...",
    }


def read_java(root: Path) -> dict | None:
    """Detect Maven or Gradle project configuration."""
    pom = root / "pom.xml"
    gradle = root / "build.gradle"
    gradle_kts = root / "build.gradle.kts"

    if _read_text(pom) is not None:
        return {
            "language": "Java",
            "build_system": "Maven",
            "build_command": "mvn verify",
            "test_command": "mvn test",
        }

    if (
        _read_text(gradle) is not None
        or _read_text(gradle_kts) is not None
    ):
        wrapper = (
            (root / "gradlew").is_file()
            or (root / "gradlew.bat").is_file()
        )

        prefix = "./gradlew" if wrapper else "gradle"

        return {
            "language": "Java",
            "build_system": "Gradle",
            "build_command": f"{prefix} build",
            "test_command": f"{prefix} test",
        }

    return None


def read_dotnet(root: Path) -> dict | None:
    """Discover .NET projects and extract project metadata safely."""
    projects = []
    all_frameworks = set()

    for current, files in _walk_repository(root):
        for filename in files:
            if not filename.lower().endswith((".csproj", ".fsproj")):
                continue

            path = current / filename

            if path.is_symlink():
                continue

            frameworks = set()
            sdk = None
            output_type = None
            is_test_project = False
            project_references = []

            content = _read_text(path)

            if content is not None:
                try:
                    element = ET.fromstring(content)
                except ET.ParseError:
                    element = None

                if element is not None:
                    sdk = element.attrib.get("Sdk")

                    for node in element.iter():
                        tag = node.tag.rsplit("}", 1)[-1]

                        if tag in {"TargetFramework", "TargetFrameworks"}:
                            if node.text:
                                frameworks.update(
                                    value.strip()
                                    for value in node.text.split(";")
                                    if value.strip()
                                )

                        elif tag == "OutputType":
                            if node.text:
                                output_type = node.text.strip()

                        elif tag == "IsTestProject":
                            if node.text:
                                is_test_project = (
                                    node.text.strip().lower() == "true"
                                )

                        elif tag == "ProjectReference":
                            reference = node.attrib.get("Include")

                            if reference:
                                project_references.append(
                                    reference.replace("\\", "/")
                                )

            relative_path = path.relative_to(root).as_posix()

            path_parts = {
                part.lower()
                for part in path.relative_to(root).parts
            }

            if not is_test_project:
                is_test_project = bool(
                    path_parts
                    & {
                        "test",
                        "tests",
                        "unittests",
                        "integrationtests",
                        "functionaltests",
                    }
                )

            is_web_project = bool(
                sdk
                and "microsoft.net.sdk.web" in sdk.lower()
            )

            is_executable = (
                is_web_project
                or (
                    output_type is not None
                    and output_type.lower() in {"exe", "winexe"}
                )
            )

            all_frameworks.update(frameworks)

            projects.append(
                {
                    "path": relative_path,
                    "frameworks": sorted(frameworks),
                    "sdk": sdk,
                    "output_type": output_type,
                    "is_test_project": is_test_project,
                    "is_web_project": is_web_project,
                    "is_executable": is_executable,
                    "project_references": sorted(
                        set(project_references)
                    ),
                }
            )

    if not projects:
        return None

    projects.sort(key=lambda project: project["path"])

    return {
        "language": ".NET",
        "frameworks": sorted(all_frameworks),
        "projects": [project["path"] for project in projects],
        "project_details": projects,
        "build_command": "dotnet build",
        "test_command": "dotnet test",
        "command_status": "suggested",
    }



def _is_python_dependency_file(filename: str) -> bool:
    """Recognize conventional Python dependency files."""
    lower_name = filename.lower()

    return (
        filename in PYTHON_DEPENDENCY_NAMES
        or (
            lower_name.startswith("requirements")
            and lower_name.endswith(".txt")
        )
    )



def _read_python_dependencies(root: Path) -> list[dict]:
    """Discover Python dependency files throughout a repository."""
    dependency_files = []

    for current, files in _walk_repository(root):
        for filename in files:
            if not _is_python_dependency_file(filename):
                continue

            path = current / filename
            content = _read_text(path)

            if content is None:
                continue

            relative = path.relative_to(root).as_posix()
            parent = path.parent.relative_to(root).as_posix()

            if filename == "pyproject.toml":
                kind = "project-manifest"
            elif filename == "setup.py":
                kind = "setup-script"
            elif filename == "setup.cfg":
                kind = "setup-configuration"
            elif filename == "Pipfile":
                kind = "dependency-manifest"
            else:
                kind = "requirements"

            dependency_files.append(
                {
                    "path": relative,
                    "directory": parent,
                    "type": kind,
                }
            )

    dependency_files.sort(key=lambda item: item["path"])

    return dependency_files


def _read_python_project_metadata(root: Path) -> dict | None:
    """Read root pyproject.toml without executing project code."""
    path = root / "pyproject.toml"
    text = _read_text(path)

    if text is None:
        return None

    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return None

    project = data.get("project", {})

    if not isinstance(project, dict):
        project = {}

    return {
        "name": project.get("name"),
        "requires_python": project.get("requires-python"),
    }


def read_python(root: Path) -> dict | None:
    """Discover Python projects, including manifestless applications."""
    root_manifest = root / "pyproject.toml"

    # Preserve the previous behavior for malformed root pyproject.toml.
    # An invalid manifest must not be treated as valid metadata.
    if root_manifest.is_file():
        metadata = _read_python_project_metadata(root)

        if metadata is None:
            return None
    else:
        metadata = None

    dependency_files = _read_python_dependencies(root)

    if metadata is None and not dependency_files:
        return None

    # Collect directories that contain Python dependency evidence.
    dependency_directories = sorted(
        {item["directory"] for item in dependency_files}
    )

    # A root pyproject.toml is stronger project evidence than
    # a nested requirements file.
    if metadata is not None:
        detection_status = "declared"
        project_directory = "."
    elif len(dependency_directories) == 1:
        detection_status = "inferred"
        project_directory = dependency_directories[0]
    else:
        detection_status = "undetermined"
        project_directory = None

    return {
        "language": "Python",
        "name": metadata.get("name") if metadata else None,
        "requires_python": (
            metadata.get("requires_python")
            if metadata
            else None
        ),
        "project_directory": project_directory,
        "detection_status": detection_status,
        "dependency_directories": dependency_directories,
        "dependency_files": dependency_files,
        "build_command": None,
        "test_command": None,
    }


def read_flutter(root: Path) -> dict | None:
    """Read Flutter/Dart project metadata."""
    text = _read_text(root / "pubspec.yaml")

    if text is None:
        return None

    name = re.search(r"(?m)^name:\s*([^\s#]+)", text)
    version = re.search(r"(?m)^version:\s*([^\s#]+)", text)

    return {
        "language": "Flutter/Dart",
        "name": name.group(1) if name else None,
        "version": version.group(1) if version else None,
        "build_command": None,
        "test_command": "flutter test",
    }


def read_projects(root: Path) -> list[dict]:
    """Read supported project metadata without executing repository code."""
    readers = (
        read_go,
        read_java,
        read_dotnet,
        read_python,
        read_flutter,
    )

    results = []

    for reader in readers:
        result = reader(root)

        if result:
            results.append(result)

    return results
