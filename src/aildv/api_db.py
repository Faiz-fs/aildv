"""API and database discovery (v0.4.0).

Read-only: AILDV discovers OpenAPI/Swagger definitions and their endpoints,
Postman/Newman collections, database technology and migration tooling, and
local database services. Contract diffs report breaking changes. AILDV only
ever probes ``127.0.0.1`` ports: it never connects to a remote or production
database.
"""

from __future__ import annotations

import json
import os
import re
import socket
import tomllib
from pathlib import Path
from typing import Any

import yaml

from aildv.inspector import IGNORED_DIRS, RepositoryInfo

_MAX_BYTES = 1_000_000
_PROBE_TIMEOUT = 0.25
_METHODS = ("get", "post", "put", "patch", "delete", "head", "options")

_DB_IMAGES = {
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL", "mysql": "MySQL",
    "mariadb": "MariaDB", "mongo": "MongoDB", "mongodb": "MongoDB",
    "mssql": "SQL Server", "redis": "Redis", "sqlite": "SQLite",
}
_DB_PACKAGES = {
    "psycopg2": "PostgreSQL", "psycopg": "PostgreSQL", "psycopg2-binary": "PostgreSQL",
    "sqlalchemy": "SQLAlchemy", "django": "Django ORM", "pymysql": "MySQL",
    "mysqlclient": "MySQL", "pymongo": "MongoDB", "mongoose": "MongoDB",
    "prisma": "Prisma", "@prisma/client": "Prisma", "npgsql": "PostgreSQL (.NET)",
}
_DB_GO_MODULES = {
    "go.mongodb.org/mongo-driver": "MongoDB",
    "github.com/redis/go-redis": "Redis",
    "github.com/go-redis/redis": "Redis",
    "github.com/lib/pq": "PostgreSQL",
    "github.com/jackc/pgx": "PostgreSQL",
    "github.com/go-sql-driver/mysql": "MySQL",
    "github.com/mattn/go-sqlite3": "SQLite",
    "gorm.io/gorm": "GORM",
}
_MIGRATION_DIRS = {
    "migrations": "generic migrations", "alembic": "Alembic",
    "flyway": "Flyway", "liquibase": "Liquibase",
}
_MIGRATION_FILES = {
    "alembic.ini": "Alembic", "flyway.conf": "Flyway",
    "liquibase.properties": "Liquibase", "schema.prisma": "Prisma Migrate",
}


def _read_document(path: Path) -> Any:
    """Read a bounded JSON or YAML document without following symlinks."""
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > _MAX_BYTES:
            return None
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return None
    try:
        if path.suffix == ".json":
            return json.loads(text)
        return yaml.safe_load(text)
    except (json.JSONDecodeError, yaml.YAMLError):
        return None


def _endpoints(document: Any) -> list[dict[str, Any]]:
    """Extract path/method endpoints from an OpenAPI document."""
    paths = document.get("paths") if isinstance(document, dict) else None
    endpoints: list[dict[str, Any]] = []
    if not isinstance(paths, dict):
        return endpoints
    for path, item in paths.items():
        if not isinstance(item, dict):
            continue
        for method in _METHODS:
            operation = item.get(method)
            if isinstance(operation, dict):
                endpoints.append(
                    {
                        "path": str(path),
                        "method": method.upper(),
                        "operation_id": operation.get("operationId"),
                        "summary": operation.get("summary"),
                    }
                )
    return sorted(endpoints, key=lambda entry: (entry["path"], entry["method"]))


def _affected(endpoints: list[dict[str, Any]], tokens: set[str]) -> list[dict[str, Any]]:
    """Return endpoints whose path/operation matches any request token."""
    if not tokens:
        return []
    matched = []
    for endpoint in endpoints:
        haystack = " ".join(
            str(value) for value in (
                endpoint["path"], endpoint["operation_id"], endpoint["summary"],
            ) if value
        ).lower()
        hits = sorted(token for token in tokens if token in haystack)
        if hits:
            matched.append({**endpoint, "matched_keywords": hits})
    return matched


def discover_api(root: Path, info: RepositoryInfo, request: str | None = None) -> dict[str, Any]:
    """Report OpenAPI definitions, endpoints, and Newman collections."""
    root = root.expanduser().resolve()
    definitions = []
    endpoints: list[dict[str, Any]] = []
    for relative in info.matched_files.get("OpenAPI", []):
        document = _read_document(root / relative)
        if not isinstance(document, dict):
            continue
        info_block = document.get("info") if isinstance(document.get("info"), dict) else {}
        found = _endpoints(document)
        definitions.append(
            {
                "path": relative,
                "title": info_block.get("title"),
                "version": info_block.get("version"),
                "endpoint_count": len(found),
            }
        )
        for endpoint in found:
            endpoints.append({**endpoint, "definition": relative})

    tokens = {
        token for token in re.findall(r"[a-z0-9]+", (request or "").lower())
        if len(token) >= 3
    }
    return {
        "definitions": definitions,
        "endpoints": endpoints,
        "affected_endpoints": _affected(endpoints, tokens),
        "newman_collections": sorted(info.matched_files.get("Postman/Newman", [])),
        "request": request,
        "note": "Read-only discovery; AILDV never calls a remote API.",
    }


def _db_from_packages(root: Path) -> set[str]:
    """Detect database technology from declared dependencies (names only)."""
    found: set[str] = set()
    package_json = root / "package.json"
    if package_json.is_file() and not package_json.is_symlink():
        try:
            data = json.loads(package_json.read_text(encoding="utf-8"))
            packages = {}
            if isinstance(data, dict):
                for key in ("dependencies", "devDependencies"):
                    if isinstance(data.get(key), dict):
                        packages.update(data[key])
            found.update(_DB_PACKAGES[name] for name in packages if name in _DB_PACKAGES)
        except (OSError, UnicodeError, json.JSONDecodeError):
            pass
    pyproject = root / "pyproject.toml"
    if pyproject.is_file() and not pyproject.is_symlink():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            deps = list(data.get("project", {}).get("dependencies", []))
            for name, label in _DB_PACKAGES.items():
                if any(str(dep).lower().startswith(name) for dep in deps):
                    found.add(label)
        except (OSError, UnicodeError, tomllib.TOMLDecodeError):
            pass
    return found


def _db_from_go_mod(root: Path) -> set[str]:
    """Detect database drivers declared in go.mod (module names only)."""
    path = root / "go.mod"
    if not path.is_file() or path.is_symlink():
        return set()
    try:
        text = path.read_text(encoding="utf-8", errors="replace")[:_MAX_BYTES]
    except OSError:
        return set()
    return {
        label for module, label in _DB_GO_MODULES.items() if module in text
    }


def _migration_markers(root: Path) -> list[dict[str, str]]:
    """Find migration directories and files by name (bounded walk)."""
    markers: list[dict[str, str]] = []
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(
            name for name in dirs
            if name not in IGNORED_DIRS and not (Path(current) / name).is_symlink()
        )
        for name in dirs:
            if name.lower() in _MIGRATION_DIRS:
                relative = (Path(current) / name).relative_to(root).as_posix()
                markers.append({"path": relative, "tool": _MIGRATION_DIRS[name.lower()]})
        for name in files:
            if name.lower() in _MIGRATION_FILES:
                relative = (Path(current) / name).relative_to(root).as_posix()
                markers.append({"path": relative, "tool": _MIGRATION_FILES[name.lower()]})
    return sorted(markers, key=lambda item: item["path"])


def discover_database(
    root: Path, info: RepositoryInfo, projects: list[dict[str, Any]]
) -> dict[str, Any]:
    """Report database technology, migration tooling, and local services."""
    root = root.expanduser().resolve()
    technologies = set(_db_from_packages(root)) | _db_from_go_mod(root)

    services = []
    for compose_file in info.matched_files.get("Docker Compose", []):
        document = _read_document(root / compose_file)
        declared = document.get("services") if isinstance(document, dict) else None
        if not isinstance(declared, dict):
            continue
        for name, service in declared.items():
            if not isinstance(service, dict):
                continue
            image = str(service.get("image") or "").split(":")[0].split("/")[-1].lower()
            if image not in _DB_IMAGES:
                continue
            ports = []
            for item in service.get("ports", []) if isinstance(service.get("ports"), list) else []:
                try:
                    ports.append(int(str(item).split("/")[0].split(":")[-1]))
                except ValueError:
                    continue
            technologies.add(_DB_IMAGES[image])
            services.append(
                {
                    "name": str(name),
                    "image": _DB_IMAGES[image],
                    "local_ports": ports,
                    "reachable": any(_local_port_open(port) for port in ports),
                }
            )

    return {
        "technologies": sorted(technologies),
        "migrations": _migration_markers(root),
        "local_services": sorted(services, key=lambda item: item["name"]),
        "note": "Local 127.0.0.1 probes only; AILDV never connects to a remote or production database.",
    }


def _local_port_open(port: int) -> bool:
    """Probe a local port only; never a remote host."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=_PROBE_TIMEOUT):
            return True
    except OSError:
        return False


def diff_openapi(base: Any, head: Any) -> dict[str, Any]:
    """Compare two OpenAPI documents and classify breaking vs additive changes."""
    changes: list[dict[str, Any]] = []
    base_paths = base.get("paths", {}) if isinstance(base, dict) else {}
    head_paths = head.get("paths", {}) if isinstance(head, dict) else {}
    base_paths = base_paths if isinstance(base_paths, dict) else {}
    head_paths = head_paths if isinstance(head_paths, dict) else {}

    for path in sorted(base_paths):
        if path not in head_paths:
            changes.append({"kind": "breaking", "change": "removed endpoint", "path": path})
            continue
        base_item = base_paths[path] if isinstance(base_paths[path], dict) else {}
        head_item = head_paths[path] if isinstance(head_paths[path], dict) else {}
        for method in _METHODS:
            if method in base_item and method not in head_item:
                changes.append(
                    {"kind": "breaking", "change": "removed method", "path": path, "method": method.upper()}
                )
    for path in sorted(head_paths):
        if path not in base_paths:
            changes.append({"kind": "additive", "change": "added endpoint", "path": path})

    def schemas(document: Any) -> dict[str, Any]:
        components = document.get("components", {}) if isinstance(document, dict) else {}
        result = components.get("schemas", {}) if isinstance(components, dict) else {}
        return result if isinstance(result, dict) else {}

    base_schemas, head_schemas = schemas(base), schemas(head)
    for name in sorted(base_schemas):
        base_schema = base_schemas[name] if isinstance(base_schemas[name], dict) else {}
        if name not in head_schemas:
            changes.append({"kind": "breaking", "change": "removed schema", "schema": name})
            continue
        head_schema = head_schemas[name] if isinstance(head_schemas[name], dict) else {}
        new_required = set(head_schema.get("required", []) or []) - set(base_schema.get("required", []) or [])
        for prop in sorted(new_required):
            changes.append(
                {"kind": "breaking", "change": "new required property", "schema": name, "property": prop}
            )
        base_props = base_schema.get("properties", {}) or {}
        head_props = head_schema.get("properties", {}) or {}
        for prop in sorted(base_props):
            if prop not in head_props:
                changes.append(
                    {"kind": "breaking", "change": "removed property", "schema": name, "property": prop}
                )
            elif (
                isinstance(base_props[prop], dict) and isinstance(head_props[prop], dict)
                and base_props[prop].get("type") != head_props[prop].get("type")
            ):
                changes.append(
                    {"kind": "breaking", "change": "changed property type", "schema": name, "property": prop}
                )

    return {
        "breaking": [change for change in changes if change["kind"] == "breaking"],
        "additive": [change for change in changes if change["kind"] == "additive"],
        "changes": changes,
    }