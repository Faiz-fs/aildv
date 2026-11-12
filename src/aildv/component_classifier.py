
"""Classify repository components from discovered file paths."""

from pathlib import PurePosixPath
from typing import Any

from aildv.inspector import RepositoryInfo

ROLE_MARKERS = {
    "performance-tests": (
        "load-test",
        "load-tests",
        "performance",
        "jmeter",
        "k6",
    ),
    "functional-tests": (
        "functionality_test",
        "functional-test",
        "functional-tests",
    ),
    "smoke-tests": (
        "smoke-test",
        "smoke-tests",
    ),
    "e2e-tests": (
        "e2e",
        "end-to-end",
    ),
    "integration-tests": (
        "integration",
        "integration-tests",
    ),
    "unit-tests": (
        "test",
        "tests",
        "__tests__",
    ),
}

INFRASTRUCTURE_MARKERS = {
    "terraform": "infrastructure",
    "tf": "infrastructure",
    ".github": "ci-cd",
    ".gitlab": "ci-cd",
}

TEST_FILES = {
    ".jmx": ("performance-tests", "JMeter"),
    ".postman_collection.json": ("smoke-tests", "Postman/Newman"),
}

MANIFEST_LANGUAGES = {
    "go.mod": "Go",
    "pom.xml": "Java",
    "build.gradle": "Java",
    "build.gradle.kts": "Java",
    "package.json": "Node.js",
    "pyproject.toml": "Python",
    "pubspec.yaml": "Flutter/Dart",
}

SOURCE_LANGUAGES = {
    "Go source": "Go",
    "Java source": "Java",
    ".NET source": ".NET",
    "Python source": "Python",
    "JavaScript source": "JavaScript",
    "TypeScript source": "TypeScript",
    "Dart source": "Dart",
}

ROOT_FILE_ROLES = {
    ".gitlab-ci.yml": "ci-cd",
    "docker-compose.yml": "runtime-infrastructure",
    "docker-compose.yaml": "runtime-infrastructure",
    "compose.yml": "runtime-infrastructure",
    "compose.yaml": "runtime-infrastructure",
}


def _classify_path(relative: str) -> tuple[str, str | None]:
    """Classify a component using file and directory evidence."""
    path = PurePosixPath(relative)
    parts = [part.lower() for part in path.parts[:-1]]
    filename = path.name.lower()

    if filename in {"e2etest.py", "e2e_test.py"}:
        return "tests", None

    if filename.startswith("test_"):
        return "tests", None

    if not parts and filename in ROOT_FILE_ROLES:
        return ROOT_FILE_ROLES[filename], None

    if parts and parts[0] in {"docs", "documentation"}:
        return "documentation", None

    for marker, role in INFRASTRUCTURE_MARKERS.items():
        if marker in parts:
            return role, None

    if filename.endswith((".tf", ".tf.json")):
        return "infrastructure", None

    tool = None
    file_role = None

    for suffix, (detected_role, detected_tool) in TEST_FILES.items():
        if filename.endswith(suffix):
            file_role = detected_role
            tool = detected_tool
            break

    for role, markers in ROLE_MARKERS.items():
        if any(marker in parts for marker in markers):
            if role == "unit-tests" and "tests" in parts:
                return "tests", tool

            return role, tool

    if file_role:
        return file_role, tool

    if filename == "dockerfile" or filename.startswith("dockerfile."):
        return "runtime-infrastructure", None

    return "application", None


def _language_for(relative: str) -> str | None:
    """Identify the language declared by a project manifest."""
    name = PurePosixPath(relative).name

    if name in MANIFEST_LANGUAGES:
        return MANIFEST_LANGUAGES[name]

    if name.endswith((".csproj", ".fsproj")):
        return ".NET"

    return None


def classify_components(
    info: RepositoryInfo,
    projects: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Classify components and identify declared or inferred projects."""
    components: dict[str, dict[str, Any]] = {}

    # Step 1: Collect repository component evidence.
    for label, paths in info.matched_files.items():
        for relative in paths:
            # A solution file indexes projects but is not itself an app.
            if relative.lower().endswith((".sln", ".slnx")):
                continue

            role, tool = _classify_path(relative)
            language = _language_for(relative) or SOURCE_LANGUAGES.get(label)

            parent = PurePosixPath(relative).parent.as_posix()

            component = components.setdefault(
                parent,
                {
                    "path": parent,
                    "roles": set(),
                    "languages": set(),
                    "tools": set(),
                    "evidence": set(),
                },
            )

            component["roles"].add(role)

            if language:
                component["languages"].add(language)

            if tool:
                component["tools"].add(tool)

            component["evidence"].add(relative)

    # Step 2: Convert components to deterministic JSON-safe values.
    result = []

    for component in components.values():
        roles = component["roles"]

        if "application" in roles:
            primary_role = "application"
        elif "tests" in roles:
            primary_role = "tests"
        else:
            primary_role = min(roles)

        result.append(
            {
                "path": component["path"],
                "role": primary_role,
                "roles": sorted(roles),
                "languages": sorted(component["languages"]),
                "tools": sorted(component["tools"]),
                "evidence": sorted(component["evidence"]),
            }
        )

    result.sort(key=lambda item: item["path"])

    # Step 3: Discover explicit application manifest boundaries.
    manifest_paths: set[str] = set()

    for paths in info.matched_files.values():
        for relative in paths:
            language = _language_for(relative)
            role, _ = _classify_path(relative)

            if language and role == "application":
                parent = PurePosixPath(relative).parent.as_posix()
                manifest_paths.add(parent)

    primary_path = None
    inferred_path = None

    # A single manifest directory is an unambiguous candidate.
    if len(manifest_paths) == 1:
        primary_path = next(iter(manifest_paths))

    # Flutter may have supporting Android Gradle modules.
    elif (
        "." in manifest_paths
        and "Flutter/Dart" in info.languages
        and "pubspec.yaml" in info.matched_files.get("Flutter/Dart", [])
        and all(
            path == "."
            or path == "android"
            or path.startswith("android/")
            for path in manifest_paths
        )
    ):
        primary_path = "."

    # Step 4: Use .NET project metadata to identify a unique web app.
    if primary_path is None and projects:
        web_projects = []

        for project_group in projects:
            if project_group.get("language") != ".NET":
                continue

            for project in project_group.get("project_details", []):
                if (
                    project.get("is_web_project") is True
                    and project.get("is_test_project") is not True
                ):
                    web_projects.append(project)

        if len(web_projects) == 1:
            web_path = PurePosixPath(
                web_projects[0]["path"]
            ).parent.as_posix()

            if any(
                component["path"] == web_path
                and component["role"] == "application"
                for component in result
            ):
                primary_path = web_path

    # Step 5: Identify a manifestless Python application candidate.
    #
    # Do not infer a Python primary when an explicit application
    # manifest already exists. This prevents supporting Python
    # utilities from overriding Go, Java, Flutter, or Node projects.
    if primary_path is None and not manifest_paths and projects:
        inferred_candidates: set[str] = set()

        for project in projects:
            if (
                project.get("language") != "Python"
                or project.get("detection_status") != "inferred"
            ):
                continue

            candidate = project.get("project_directory")

            if not isinstance(candidate, str):
                continue

            prefix = "" if candidate == "." else candidate + "/"

            # Require actual Python application source evidence.
            has_python_source = any(
                path.startswith(prefix)
                and _classify_path(path)[0] == "application"
                for path in info.matched_files.get("Python source", [])
            )

            # The candidate must also be an application component.
            has_application_component = any(
                component["path"] == candidate
                and component["role"] == "application"
                for component in result
            )

            if has_python_source and has_application_component:
                inferred_candidates.add(candidate)

        # Multiple candidates remain ambiguous.
        if len(inferred_candidates) == 1:
            inferred_path = next(iter(inferred_candidates))
            primary_path = inferred_path

    # Step 6: Resolve the primary component.
    primary = None

    if primary_path is not None:
        primary = next(
            (
                component
                for component in result
                if component["path"] == primary_path
                and component["role"] == "application"
            ),
            None,
        )

    # Mark inferred primary projects explicitly.
    if primary is not None and inferred_path is not None:
        primary = {
            **primary,
            "detection_status": "inferred",
        }

    # Step 7: Build the project map.
    #
    # Include both explicit manifest boundaries and a supported
    # inferred Python boundary.
    all_boundaries = manifest_paths | (
        {inferred_path} if inferred_path else set()
    )

    boundaries = sorted(
        all_boundaries,
        key=lambda item: (
            -len(PurePosixPath(item).parts),
            item,
        ),
    )

    project_map = []

    for boundary in sorted(all_boundaries):
        manifest_files = sorted(
            {
                path
                for paths in info.matched_files.values()
                for path in paths
                if PurePosixPath(path).parent.as_posix() == boundary
                and _language_for(path)
            }
        )

        # Dependency files provide evidence for inferred Python
        # project boundaries, even without pyproject.toml.
        if boundary == inferred_path:
            for project in projects or []:
                if project.get("language") != "Python":
                    continue

                manifest_files.extend(
                    item["path"]
                    for item in project.get("dependency_files", [])
                    if item.get("directory") == boundary
                )

            manifest_files = sorted(set(manifest_files))

        # Group components under their nearest applicable boundary.
        owned = []

        for component in result:
            component_path = component["path"]

            belongs_to_boundary = (
                component_path == boundary
                or boundary == "."
                or component_path.startswith(boundary + "/")
            )

            if not belongs_to_boundary:
                continue

            closest = next(
                (
                    candidate
                    for candidate in boundaries
                    if component_path == candidate
                    or candidate == "."
                    or component_path.startswith(candidate + "/")
                ),
                None,
            )

            if closest == boundary:
                owned.append(component_path)

        project_map.append(
            {
                "path": boundary,
                "manifests": manifest_files,
                "component_paths": owned,
                "primary": (
                    primary is not None
                    and primary["path"] == boundary
                ),
                "detection_status": (
                    "inferred"
                    if boundary == inferred_path
                    else "declared"
                ),
            }
        )

    return {
        "primary_project": primary,
        "components": result,
        "project_map": project_map,
    }
