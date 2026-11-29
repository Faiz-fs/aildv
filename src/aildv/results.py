"""Consistent structured-result envelope (v0.8.0).

Machine-readable outputs carry a ``schema_version`` and the ``command`` that
produced them so a consumer can rely on the shape. New fields may be added
within a schema version; existing fields are never renamed or removed.
"""

from __future__ import annotations

from typing import Any

SCHEMA_VERSION = 1


def envelope(command: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Wrap a payload with the schema version and producing command."""
    return {"schema_version": SCHEMA_VERSION, "command": command, **payload}