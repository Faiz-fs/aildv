
"""Safely inspect supported project configuration files."""

import json
from pathlib import Path
from typing import Any

MAX_CONFIG_BYTES = 1_000_000

FRAMEWORK_PACKAGES = {
    "react": "React",
    "next": "Next.js",
    "vue": "Vue",
    "nuxt": "Nuxt",
    "@angular/core": "Angular",
    "svelte": "Svelte",
    "@sveltejs/kit": "SvelteKit",
    "express": "Express",
    "fastify": "Fastify",
    "nestjs": "NestJS",
    "@nestjs/core": "NestJS",
    "vite": "Vite",
}

TEST_PACKAGES = {
    "vitest": "Vitest",
    "jest": "Jest",
    "@playwright/test": "Playwright",
    "cypress": "Cypress",
    "mocha": "Mocha",
}

def detect_package_manager(root: Path) -> str | None:
    """Detect a package manager from its lockfile."""
    lockfiles = {
        "pnpm-lock.yaml": "pnpm",
        "yarn.lock": "yarn",
        "bun.lockb": "bun",
        "bun.lock": "bun",
        "package-lock.json": "npm",
        "npm-shrinkwrap.json": "npm",
    }

    detected = [
        manager
        for filename, manager in lockfiles.items()
        if (root / filename).is_file()
        and not (root / filename).is_symlink()
    ]

    return detected[0] if len(set(detected)) == 1 else None

def read_package_json(root: Path) -> dict[str, Any]:
    """Read package.json without executing project scripts or dependencies."""
    path = root / "package.json"

    if not path.is_file() or path.is_symlink():
        return {}

    if path.stat().st_size > MAX_CONFIG_BYTES:
        return {"error": "package.json exceeds the permitted size"}

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        return {"error": f"Unable to parse package.json: {error.__class__.__name__}"}

    if not isinstance(data, dict):
        return {"error": "package.json must contain an object"}

    dependencies = data.get("dependencies", {})
    dev_dependencies = data.get("devDependencies", {})

    packages = {
        **(dependencies if isinstance(dependencies, dict) else {}),
        **(dev_dependencies if isinstance(dev_dependencies, dict) else {}),
    }

    scripts = data.get("scripts", {})
    if not isinstance(scripts, dict):
        scripts = {}

    package_manager = data.get("packageManager")
    if not isinstance(package_manager, str) or not package_manager.strip():
        package_manager = detect_package_manager(root)

    return {
        "name": data.get("name") if isinstance(data.get("name"), str) else None,
        "package_manager": package_manager,
        "frameworks": sorted({
            label
            for package, label in FRAMEWORK_PACKAGES.items()
            if package in packages
        }),
        "test_tools": sorted({
            label
            for package, label in TEST_PACKAGES.items()
            if package in packages
        }),
        "scripts": {
            name: command
            for name, command in scripts.items()
            if isinstance(name, str) and isinstance(command, str)
        },
    }
