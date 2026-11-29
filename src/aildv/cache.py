"""Local cache with signature-based invalidation (v0.8.0).

The cache is opt-in and lives in ``.aildv/cache.json``. An entry is only
returned when the repository signature (file paths, sizes, and mtimes) still
matches, so a changed repository always recomputes. A malformed or missing
cache file is treated as empty.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from aildv.inspector import IGNORED_DIRS

CACHE_FILE = ".aildv/cache.json"
_MAX_ENTRIES = 20
_MAX_FILES = 20000

# The cache directory must not be part of the signature, or writing the cache
# would invalidate its own entry.
_SIGNATURE_IGNORED = IGNORED_DIRS | {".aildv"}


def repo_signature(root: Path) -> str:
    """Hash repository paths, sizes, and mtimes (ignoring generated dirs)."""
    root = root.expanduser().resolve()
    digest = hashlib.sha256()
    count = 0
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(
            name for name in dirs
            if name not in _SIGNATURE_IGNORED and not (Path(current) / name).is_symlink()
        )
        for name in sorted(files):
            path = Path(current) / name
            if path.is_symlink():
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            relative = path.relative_to(root).as_posix()
            digest.update(f"{relative}:{stat.st_size}:{int(stat.st_mtime)}".encode())
            count += 1
            if count >= _MAX_FILES:
                break
        if count >= _MAX_FILES:
            break
    return digest.hexdigest()


def _load(root: Path) -> dict[str, Any]:
    path = root.expanduser().resolve() / CACHE_FILE
    try:
        if path.is_symlink() or not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def read_cache(root: Path, key: str) -> Any | None:
    """Return a cached value only when the repository signature still matches."""
    entry = _load(root).get(key)
    if not isinstance(entry, dict):
        return None
    if entry.get("signature") != repo_signature(root):
        return None
    return entry.get("value")


def write_cache(root: Path, key: str, value: Any) -> None:
    """Store a value under the current repository signature."""
    root = root.expanduser().resolve()
    data = _load(root)
    data[key] = {"signature": repo_signature(root), "value": value}
    if len(data) > _MAX_ENTRIES:
        for stale in list(data)[:-_MAX_ENTRIES]:
            del data[stale]
    path = root / CACHE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")