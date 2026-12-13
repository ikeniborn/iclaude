"""Loopback checks and secret redaction adapted from icodex-mcp/security.py."""

from __future__ import annotations

import hmac
import ipaddress
import re
from collections.abc import Iterable, Mapping
from urllib.parse import urlparse

_SECRET_PATTERNS = (
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-+/=]{8,}", re.IGNORECASE),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}\b"),
    re.compile(
        r"((?:ANTHROPIC_API_KEY|ANTHROPIC_AUTH_TOKEN|OPENAI_API_KEY|FRAMEWORK_WEBSEARCH_TOKEN|"
        r"IWIKI_[A-Z0-9_]*(?:KEY|TOKEN|PASSWORD|SECRET)|"
        r"ICLAUDE_[A-Z0-9_]*(?:KEY|TOKEN|PASSWORD|SECRET)|"
        r"ICODEX_[A-Z0-9_]*(?:KEY|TOKEN|PASSWORD|SECRET)|"
        r"CLAUDE_[A-Z0-9_]*(?:KEY|TOKEN|PASSWORD|SECRET))=)\S+"
    ),
)

_SECRET_ENV_SUFFIXES = ("_KEY", "_TOKEN", "_PASSWORD", "_SECRET")
_SECRET_ENV_NAMES = frozenset({"API_KEY", "AUTH_TOKEN", "PASSWORD", "SECRET"})

def is_loopback_host(host: str) -> bool:
    """Return True strictly for loopback addresses (127.0.0.0/8, ::1, localhost)."""
    h = host.strip().lower()
    if not h:
        return False
    if h.startswith("[") and h.endswith("]"):
        h = h[1:-1]
    if h == "localhost":
        return True
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return False


def validate_http_host_header(host_header: str | None) -> bool:
    """Ensure HTTP Host header points to loopback only (blocks DNS rebinding)."""
    if not host_header:
        return False
    raw = host_header.strip()
    if raw.startswith("["):
        end = raw.find("]")
        if end == -1:
            return False
        host = raw[1:end]
        rest = raw[end + 1 :]
        if rest and not re.match(r"^:[0-9]{1,5}$", rest):
            return False
    else:
        parts = raw.split(":")
        if len(parts) > 2:
            return False
        host = parts[0]
        if len(parts) == 2 and not re.match(r"^[0-9]{1,5}$", parts[1]):
            return False
    return is_loopback_host(host)


def validate_http_origin(origin_header: str | None) -> bool:
    """Validate Origin header on HTTP requests.

    Non-browser CLI harnesses omit Origin (allowed when Bearer token is valid).
    When Origin is present, it must be a loopback http(s) origin.
    """
    if origin_header is None or origin_header.strip() == "":
        return True
    origin = origin_header.strip()
    try:
        parsed = urlparse(origin)
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    if not parsed.hostname:
        return False
    return is_loopback_host(parsed.hostname)


def validate_bearer_token(auth_header: str | None, expected_token: str) -> bool:
    """Constant-time validation of Authorization: Bearer <token>."""
    if not expected_token or not auth_header:
        return False
    parts = auth_header.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return False
    supplied = parts[1].strip()
    if not supplied:
        return False
    return hmac.compare_digest(supplied.encode("utf-8"), expected_token.encode("utf-8"))


def collect_env_secrets(
    env: Mapping[str, str],
    extra: Iterable[str] = (),
) -> tuple[str, ...]:
    """Collect configured secret values (len >= 6) for redaction in telemetry and debug logs."""
    seen: list[str] = []

    def _add(val: str | None) -> None:
        if not isinstance(val, str):
            return
        cleaned = val.strip()
        if len(cleaned) >= 6 and cleaned not in seen:
            seen.append(cleaned)

    for item in extra:
        _add(item)
    for key, val in env.items():
        upper = key.upper()
        if upper in _SECRET_ENV_NAMES or upper.endswith(_SECRET_ENV_SUFFIXES):
            _add(val)
    return tuple(seen)


def redact_secrets(text: str, extra_secrets: tuple[str, ...] = ()) -> str:
    """Redact tokens, API keys, and configured secret strings from diagnostics and telemetry."""
    out = text
    for secret in extra_secrets:
        if secret and len(secret) >= 6:
            out = out.replace(secret, "[REDACTED]")
    for pat in _SECRET_PATTERNS:
        out = pat.sub(lambda m: f"{m.group(1)}[REDACTED]" if m.lastindex else "[REDACTED]", out)
    return out
