"""HMAC-SHA256 webhook signature creation and constant-time verification."""

import hashlib
import hmac
import time


class SignatureVerificationError(Exception):
    """Raised when webhook signature or timestamp verification fails."""


def compute_signature(
    secret: str,
    raw_body: bytes,
    timestamp: int | None = None,
) -> str:
    """Compute X-HookForge-Signature header value over exact raw bytes.

    When timestamp is provided, signs `{timestamp}.` + raw_body.
    Otherwise signs raw_body directly.
    """
    payload = raw_body if timestamp is None else f"{timestamp}.".encode() + raw_body
    digest = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_signature(
    secret: str,
    raw_body: bytes,
    signature_header: str | None,
    *,
    timestamp_header: str | None = None,
    require_timestamp: bool = False,
    tolerance_seconds: int = 300,
    now_epoch: int | None = None,
) -> None:
    """Verify HMAC-SHA256 signature and optional timestamp tolerance in constant time."""
    if not signature_header:
        raise SignatureVerificationError("Missing X-HookForge-Signature header")

    if not signature_header.startswith("sha256="):
        raise SignatureVerificationError("Invalid signature format; expected sha256=<hex>")

    provided_hex = signature_header[len("sha256=") :].strip().lower()
    if len(provided_hex) != 64:
        raise SignatureVerificationError("Invalid SHA-256 hex digest length")

    parsed_ts: int | None = None
    if timestamp_header is not None:
        try:
            parsed_ts = int(timestamp_header.strip())
        except ValueError as exc:
            raise SignatureVerificationError("Invalid X-HookForge-Timestamp header") from exc

        current_time = int(time.time()) if now_epoch is None else now_epoch
        if abs(current_time - parsed_ts) > tolerance_seconds:
            raise SignatureVerificationError("Webhook timestamp outside allowed tolerance")
    elif require_timestamp:
        raise SignatureVerificationError("Missing required X-HookForge-Timestamp header")

    expected = compute_signature(secret, raw_body, timestamp=parsed_ts)
    expected_hex = expected[len("sha256=") :]

    if not hmac.compare_digest(provided_hex, expected_hex):
        raise SignatureVerificationError("Webhook signature mismatch")
