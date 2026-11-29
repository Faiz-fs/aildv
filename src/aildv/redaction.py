"""Redact secret values in AILDV diagnostics without inspecting credential validity.

This is an output-boundary utility, not a credential scanner or access policy.
Local development commands may still receive credentials through their normal
process environment; AILDV never needs to print or persist those values.
"""

import re
from typing import Any

MASK = "[REDACTED]"

# Key names are intentionally narrow: don't hide useful AWS_PROFILE, AWS_REGION,
# model/image locations, or ordinary user configuration values.
_SECRET_KEY = (
    r"(?:aws_access_key_id|aws_secret_access_key|aws_session_token|"
    r"access_token|refresh_token|id_token|client_secret|api[_-]?key|"
    r"authorization|bearer_token|auth_token|token|x-api-key|password|private_key)"
)
_SECRET_FIELD = re.compile(rf"^{_SECRET_KEY}$", re.IGNORECASE)

# JSON fields and env/key-value settings (including values wrapped in quotes).
_JSON_FIELD = re.compile(
    rf'(?P<prefix>["\']{_SECRET_KEY}["\']\s*:\s*)'
    r'(?P<value>"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|[^,}\s]+)',
    re.IGNORECASE,
)
_ASSIGNMENT = re.compile(
    rf'(?P<prefix>(?<![\w-])(?!authorization\s*:){_SECRET_KEY}\s*[=:]\s*)'
    r'(?P<value>"[^"\r\n]*"|\'[^\'\r\n]*\'|[^\s,;&]+)',
    re.IGNORECASE,
)
_AUTH_HEADER = re.compile(
    r'(?P<prefix>\b(?:Authorization|Proxy-Authorization)\s*:\s*'
    r'(?:Bearer|Basic|Token)\s+)(?P<value>[^\s"\']+)',
    re.IGNORECASE,
)
_AWS_KEY = re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")
_QUERY_PARAM = re.compile(
    rf'(?P<prefix>[?&]{_SECRET_KEY}=)(?P<value>[^&#\s]+)',
    re.IGNORECASE,
)
_FLAG = re.compile(
    r'(?P<prefix>(?<!\w)--(?:token|access-token|refresh-token|api-key|'
    r'client-secret|password|aws-secret-access-key)(?:=|\s+))'
    r'(?P<value>"[^"\r\n]*"|\'[^\'\r\n]*\'|[^\s]+)',
    re.IGNORECASE,
)


def _replace(match: re.Match[str]) -> str:
    """Preserve a safe key/header and replace only its value."""
    return match.group(0) if match.group("value") == MASK else match.group("prefix") + MASK


def redact(value: str) -> str:
    """Best-effort redaction of known secret formats in untrusted diagnostic text.

    This cannot guarantee that arbitrary secrets with no recognizable context
    are removed. Do not use it as permission to print complete environments.
    """
    result = value
    for pattern in (_JSON_FIELD, _QUERY_PARAM, _FLAG, _AUTH_HEADER, _ASSIGNMENT):
        result = pattern.sub(_replace, result)
    return _AWS_KEY.sub(MASK, result)


def redact_data(value: Any) -> Any:
    """Return a sanitized copy of JSON-like data, retaining shape and safe fields."""
    if isinstance(value, dict):
        return {
            key: MASK if isinstance(key, str) and _SECRET_FIELD.fullmatch(key)
            else redact_data(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        # argv usually stores flag and value as separate list entries.
        sanitized = []
        previous_is_secret_flag = False
        for item in value:
            if previous_is_secret_flag and isinstance(item, str):
                sanitized.append(MASK)
            else:
                sanitized.append(redact_data(item))
            previous_is_secret_flag = (
                isinstance(item, str)
                and item.lower() in {
                    "--token", "--access-token", "--refresh-token", "--api-key",
                    "--client-secret", "--password", "--aws-secret-access-key",
                }
            )
        return sanitized
    if isinstance(value, tuple):
        return tuple(redact_data(item) for item in value)
    if isinstance(value, str):
        return redact(value)
    return value
