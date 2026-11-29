"""Local service orchestration discovery (v0.3.0).

Read-only by default: AILDV reports the Compose service graph, published
ports/URLs (never secrets), whether each service already appears to be
listening, and a local start/stop plan. Start/stop run only with explicit
approval, use argument arrays with ``shell=False``, and never start a
duplicate of a service that is already listening. A service that fails to
become healthy is reported as ``service-startup-failed`` -- distinct from a
test ``failed``.
"""

from __future__ import annotations

import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

import yaml

from aildv.inspector import RepositoryInfo

_MAX_CONFIG_BYTES = 512_000
_PROBE_TIMEOUT = 0.25
_HEALTH_POLL_SECONDS = 0.5


def _read_yaml(path: Path) -> Any:
    """Read a bounded, regular YAML file without following symlinks."""
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > _MAX_CONFIG_BYTES:
            return None
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError):
        return None


def _published_ports(value: Any) -> list[dict[str, int]]:
    """Extract published host ports from a Compose ``ports`` entry."""
    ports: list[dict[str, int]] = []
    if not isinstance(value, list):
        return ports
    for item in value:
        text = str(item).split("/", 1)[0]
        parts = text.split(":")
        try:
            if len(parts) == 1:
                host = container = int(parts[0])
            elif len(parts) == 2:
                host, container = int(parts[0]), int(parts[1])
            else:  # IP:HOST:CONTAINER
                host, container = int(parts[1]), int(parts[2])
        except (ValueError, IndexError):
            continue
        ports.append({"host": host, "container": container})
    return ports


def _depends(value: Any) -> list[str]:
    """Normalize Compose ``depends_on`` (list or mapping) to names."""
    if isinstance(value, list):
        return [str(item) for item in value if isinstance(item, str)]
    if isinstance(value, dict):
        return [str(key) for key in value]
    return []


def _port_open(port: int, host: str = "127.0.0.1") -> bool:
    """Return True when something is already listening on the local port."""
    try:
        with socket.create_connection((host, port), timeout=_PROBE_TIMEOUT):
            return True
    except OSError:
        return False


def _compose_prefix(root: Path, compose_file: str) -> list[str] | None:
    """Choose a local Compose invocation, or None when Docker is unavailable."""
    if shutil.which("docker-compose"):
        return ["docker-compose", "-f", str(root / compose_file)]
    if shutil.which("docker"):
        return ["docker", "compose", "-f", str(root / compose_file)]
    return None


def discover_services(root: Path, info: RepositoryInfo) -> dict[str, Any]:
    """Report the Compose service graph and local running state (read-only)."""
    root = root.expanduser().resolve()
    compose_files = list(info.matched_files.get("Docker Compose", []))
    services: list[dict[str, Any]] = []

    for compose_file in compose_files:
        document = _read_yaml(root / compose_file)
        declared = document.get("services") if isinstance(document, dict) else None
        if not isinstance(declared, dict):
            continue
        for name, service in declared.items():
            if not isinstance(service, dict):
                continue
            ports = _published_ports(service.get("ports"))
            services.append(
                {
                    "name": str(name),
                    "file": compose_file,
                    "image": service.get("image") if isinstance(service.get("image"), str) else None,
                    "build": bool(service.get("build")),
                    "depends_on": sorted(_depends(service.get("depends_on"))),
                    "ports": ports,
                    "endpoints": [f"http://localhost:{port['host']}" for port in ports],
                    "healthcheck": bool(service.get("healthcheck")),
                    "running": any(_port_open(port["host"]) for port in ports),
                }
            )

    services.sort(key=lambda item: item["name"])
    pending = [service for service in services if not service["running"]]

    start_plan: list[dict[str, Any]] = []
    stop_plan: list[dict[str, Any]] = []
    for compose_file in compose_files:
        prefix = _compose_prefix(root, compose_file)
        if prefix is None:
            continue
        names = [service["name"] for service in pending if service["file"] == compose_file]
        if names:
            start_plan.append({"file": compose_file, "argv": [*prefix, "up", "-d", *names]})
        stop_plan.append({"file": compose_file, "argv": [*prefix, "down"]})

    return {
        "compose_files": compose_files,
        "services": services,
        "graph": {service["name"]: service["depends_on"] for service in services},
        "already_running": [service["name"] for service in services if service["running"]],
        "start_plan": start_plan,
        "stop_plan": stop_plan,
        "docker_available": _compose_prefix(root, compose_files[0]) is not None if compose_files else False,
        "note": "Ports/URLs only; environment values are never read.",
    }


def _wait_healthy(service: dict[str, Any], timeout: float) -> bool:
    """Poll a service's published ports until one accepts a connection."""
    deadline = time.monotonic() + timeout
    ports = [port["host"] for port in service["ports"]]
    if not ports:
        return True  # nothing to probe; treat as started
    while time.monotonic() < deadline:
        if any(_port_open(port) for port in ports):
            return True
        time.sleep(_HEALTH_POLL_SECONDS)
    return False


def start_services(
    report: dict[str, Any], timeout: float = 60.0
) -> list[dict[str, Any]]:
    """Start pending services with explicit approval; never start duplicates.

    Returns one structured result per Compose file. A service that never
    becomes healthy yields ``service-startup-failed``.
    """
    results: list[dict[str, Any]] = []
    for plan in report.get("start_plan", []):
        argv = list(plan["argv"])
        result: dict[str, Any] = {"file": plan["file"], "argv": argv, "status": "planned"}
        if not (Path(argv[0]).is_file() or shutil.which(argv[0])):
            result.update(status="blocked", reason=f"Executable unavailable: {argv[0]}")
            results.append(result)
            continue
        started = time.monotonic()
        try:
            completed = subprocess.run(
                argv, cwd=str(Path(argv[argv.index("-f") + 1]).parent),
                capture_output=True, text=True, timeout=timeout,
                shell=False, check=False, errors="replace",
            )
        except subprocess.TimeoutExpired:
            result.update(status="service-startup-failed", duration_seconds=round(timeout, 2))
            results.append(result)
            continue
        except OSError as exc:
            result.update(status="blocked", reason=f"Cannot start services: {type(exc).__name__}")
            results.append(result)
            continue
        result["exit_code"] = completed.returncode
        result["duration_seconds"] = round(time.monotonic() - started, 2)
        if completed.returncode != 0:
            result.update(status="service-startup-failed", reason="Compose up failed")
            results.append(result)
            continue
        unhealthy = [
            service["name"]
            for service in report.get("services", [])
            if service["file"] == plan["file"] and not _wait_healthy(service, timeout)
        ]
        if unhealthy:
            result.update(
                status="service-startup-failed",
                reason="Services did not become healthy: " + ", ".join(unhealthy),
            )
        else:
            result["status"] = "started"
        results.append(result)
    return results


def stop_services(report: dict[str, Any], timeout: float = 60.0) -> list[dict[str, Any]]:
    """Stop Compose services with explicit approval."""
    results: list[dict[str, Any]] = []
    for plan in report.get("stop_plan", []):
        argv = list(plan["argv"])
        result: dict[str, Any] = {"file": plan["file"], "argv": argv, "status": "planned"}
        if not (Path(argv[0]).is_file() or shutil.which(argv[0])):
            result.update(status="blocked", reason=f"Executable unavailable: {argv[0]}")
            results.append(result)
            continue
        try:
            completed = subprocess.run(
                argv, capture_output=True, text=True, timeout=timeout,
                shell=False, check=False, errors="replace",
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            result.update(status="blocked", reason=f"Cannot stop services: {type(exc).__name__}")
            results.append(result)
            continue
        result.update(status="stopped" if completed.returncode == 0 else "service-stop-failed")
        results.append(result)
    return results