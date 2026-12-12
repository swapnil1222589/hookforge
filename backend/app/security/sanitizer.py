"""Header and payload sanitization utilities."""

SENSITIVE_HEADER_NAMES = {
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "x-auth-token",
    "x-hookforge-secret",
    "x-csrf-token",
}


def sanitize_headers(headers: dict[str, str]) -> dict[str, str]:
    """Redact sensitive HTTP headers before persistence or API exposure."""
    sanitized: dict[str, str] = {}
    for key, value in headers.items():
        lower_key = key.lower()
        if lower_key in SENSITIVE_HEADER_NAMES or "secret" in lower_key or "token" in lower_key:
            sanitized[key] = "[REDACTED]"
        else:
            sanitized[key] = value
    return sanitized
