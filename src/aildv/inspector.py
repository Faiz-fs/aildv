
"""Read-only, lightweight repository inspection for AILDV."""

import json
import os
from dataclasses import asdict, dataclass
from fnmatch import fnmatch
from pathlib import Path

IGNORED_DIRS = {
    ".git", ".venv", "venv", "node_modules", "__pycache__",
    ".gradle", ".idea", ".dart_tool", ".next", ".terraform",
    "bin", "obj", "target", "build", "dist", "coverage",
    ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "vendor", ".svn", ".turbo", ".cache",
}

MANIFESTS = {
    "Go": ("go.mod",),
    "Java": ("pom.xml", "build.gradle", "build.gradle.kts"),
    ".NET": ("*.sln", "*.slnx", "*.csproj", "*.fsproj"),
    "Python": ("pyproject.toml", "requirements.txt", "Pipfile", "setup.py"),
    "Node.js": ("package.json",),
    "Flutter/Dart": ("pubspec.yaml",),
}

BUILD_TOOLS = {
    "Go modules": ("go.mod",),
    "Maven": ("pom.xml", "mvnw", "mvnw.cmd"),
    "Gradle": ("build.gradle", "build.gradle.kts", "gradlew"),
    ".NET SDK": ("*.sln", "*.slnx", "*.csproj"),
    "npm ecosystem": ("package.json",),
    "Python packaging": ("pyproject.toml", "setup.py"),
    "Flutter/Pub": ("pubspec.yaml",),
}

INFRASTRUCTURE = {
    "Docker": ("Dockerfile", "Dockerfile.*", "*.Dockerfile"),
    "Docker Compose": (
        "docker-compose.yml", "docker-compose.yaml",
        "compose.yml", "compose.yaml",
        "docker-compose.*.yml", "docker-compose.*.yaml",
    ),
    "GitLab CI": (".gitlab-ci.yml", ".gitlab-ci.yaml"),
    "GitHub Actions": (".github/workflows/*.yml", ".github/workflows/*.yaml"),
    "Terraform": ("*.tf",),
    "OpenAPI": (
        "openapi.yml", "openapi.yaml", "openapi.json",
        "swagger.yml", "swagger.yaml", "swagger.json",
        "*openapi*.yml", "*openapi*.yaml",
    ),
}

TEST_TOOLS = {
    "Go tests": ("*_test.go",),
    "pytest": ("pytest.ini", "conftest.py", "test_*.py", "*_test.py"),
    "Java tests": ("*Test.java", "*Tests.java"),
    ".NET tests": ("*Tests.csproj", "*Test.csproj"),
    "JavaScript tests": ("*.test.js", "*.test.ts", "*.spec.js", "*.spec.ts"),
    "Flutter tests": ("*_test.dart",),
    "Postman/Newman": ("*.postman_collection.json",),
    "JMeter": ("*.jmx",),
    "Playwright": ("playwright.config.*",),
    "k6": ("*.k6.js",),
}

SOURCE_FILES = {
    "Go source": ("*.go",),
    "Java source": ("*.java",),
    ".NET source": ("*.cs", "*.fs"),
    "Python source": ("*.py",),
    "JavaScript source": ("*.js", "*.jsx", "*.mjs"),
    "TypeScript source": ("*.ts", "*.tsx"),
    "Dart source": ("*.dart",),
}



@dataclass
class RepositoryInfo:
    """Detected repository metadata, without source-code content."""

    path: str
    languages: list[str]
    build_tools: list[str]
    infrastructure: list[str]
    test_tools: list[str]
    matched_files: dict[str, list[str]]
    files_scanned: int
    truncated: bool

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)


def _matches(path: Path, relative: str, patterns: tuple[str, ...]) -> bool:
    """Match a filename or repository-relative path."""
    name = path.name
    return any(
        fnmatch(name, pattern) or fnmatch(relative, pattern)
        for pattern in patterns
    )


def _is_generated_or_vendored(relative: str) -> bool:
    """Ignore known third-party/generated paths, never user-owned generic lib/."""
    parts = relative.replace("\\", "/").lower().split("/")
    for index, part in enumerate(parts):
        if part == "wwwroot" and parts[index + 1:index + 2] == ["lib"]:
            return True
    return (
        parts[:3] == ["ios", "flutter", "ephemeral"]
        or parts[:7] == ["android", "app", "src", "main", "java", "io", "flutter"]
    )


def inspect_repository(root: Path, max_files: int = 20000) -> RepositoryInfo:
    """Inspect repository filenames without reading or modifying content."""
    root = root.expanduser().resolve()

    if not root.is_dir():
        raise NotADirectoryError(f"Not a directory: {root}")

    categories = {
        "languages": MANIFESTS,
        "build_tools": BUILD_TOOLS,
        "infrastructure": INFRASTRUCTURE,
        "test_tools": TEST_TOOLS,
        "source_files": SOURCE_FILES,
    }

    detected = {category: set() for category in categories}
    matched_files: dict[str, list[str]] = {}
    scanned = 0
    truncated = False

    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(
            directory for directory in dirs
            if directory not in IGNORED_DIRS
            and not (Path(current) / directory).is_symlink()
        )

        for filename in sorted(files):
            path = Path(current) / filename

            if path.is_symlink():
                continue

            if scanned >= max_files:
                truncated = True
                break

            scanned += 1
            relative = path.relative_to(root).as_posix()
            if _is_generated_or_vendored(relative):
                continue

            for category, definitions in categories.items():
                if category == "source_files" and (
                    filename.endswith(("_test.go", "_test.py", "_test.dart", ".test.js", ".test.ts", ".spec.js", ".spec.ts", ".spec.tsx", ".test.tsx"))
                    or filename.startswith("test_")
                    or any(
                        part.lower() in {"tests", "test", "__tests__"}
                        for part in Path(relative).parts[:-1]
                    )
                ):
                    continue
                for label, patterns in definitions.items():
                    if _matches(path, relative, patterns):
                        detected[category].add(label)
                        matches = matched_files.setdefault(label, [])
                        if len(matches) < 500:
                            matches.append(relative)

        if truncated:
            break

    return RepositoryInfo(
        path=str(root),
        languages=sorted(detected["languages"]),
        build_tools=sorted(detected["build_tools"]),
        infrastructure=sorted(detected["infrastructure"]),
        test_tools=sorted(detected["test_tools"]),
        matched_files=dict(sorted(matched_files.items())),
        files_scanned=scanned,
        truncated=truncated,
    )
