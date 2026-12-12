"""Loopback checks adapted from icodex-mcp/security.py."""
import hmac
import ipaddress
import re
from urllib.parse import urlparse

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
