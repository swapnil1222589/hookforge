"""Stub-free async HTTP delivery engine with SSRF pinning and retry scheduling."""

import ipaddress
import random
import time
import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.endpoint import Endpoint
from app.models.event import Delivery, DeliveryAttempt, Event, RetryJob
from app.security.sanitizer import sanitize_headers
from app.security.ssrf import SSRFProtectionError, validate_destination_url
from app.services.dispatcher import create_retry_job_record, dispatch_delivery


def compute_retry_delay(backoff_schedule: list[int], retry_index: int, jitter: bool = True) -> int:
    """Compute delay in seconds with optional +/- 20% random jitter."""
    if not backoff_schedule:
        base = min(600, 5 * (2**retry_index))
    elif retry_index < len(backoff_schedule):
        base = backoff_schedule[retry_index]
    else:
        base = backoff_schedule[-1]

    if not jitter or base <= 0:
        return max(0, int(base))
    delta = max(1, int(base * 0.2))
    return max(1, base + random.randint(-delta, delta))  # noqa: S311


class _PinnedSSRFTransport(httpx.AsyncHTTPTransport):
    """Transport pinning hostname resolution to a validated IP against DNS rebinding."""

    def __init__(self, target_host: str, resolved_ip: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self.target_host = target_host
        self.resolved_ip = resolved_ip

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        # Preserve original Host header and TLS SNI while routing TCP socket to validated IP
        if "host" not in request.headers:
            request.headers["host"] = self.target_host
        try:
            ipaddress.ip_address(self.target_host)
        except ValueError:
            request.extensions["sni_hostname"] = self.target_host
        return await super().handle_async_request(request)


async def perform_http_post(
    *,
    destination_url: str,
    raw_body: str,
    headers: dict[str, str],
    timeout_seconds: float,
    allow_private: bool,
    max_response_bytes: int,
    http_client: httpx.AsyncClient | None = None,
) -> tuple[bool, int | None, dict[str, str] | None, str | None, int, str | None]:
    """Perform SSRF-validated HTTP POST delivery without following redirects."""
    start = time.monotonic()
    try:
        validated = validate_destination_url(
            destination_url,
            allow_private=allow_private,
            resolve_dns=http_client is None,
        )
    except SSRFProtectionError as exc:
        duration_ms = int((time.monotonic() - start) * 1000)
        return False, None, None, None, duration_ms, f"SSRF blocked: {exc}"

    outbound_headers = {
        "Content-Type": "application/json",
        "User-Agent": "HookForge-Webhook-Dispatcher/0.1",
        "Host": validated.hostname
        if validated.port in (80, 443)
        else f"{validated.hostname}:{validated.port}",
        **headers,
    }

    try:
        if http_client is not None:
            resp = await http_client.post(
                destination_url,
                content=raw_body.encode("utf-8"),
                headers=outbound_headers,
                timeout=timeout_seconds,
                follow_redirects=False,
            )
        else:
            transport = _PinnedSSRFTransport(validated.hostname, validated.resolved_ip)
            async with httpx.AsyncClient(transport=transport, follow_redirects=False) as client:
                resp = await client.post(
                    validated.pinned_url,
                    content=raw_body.encode("utf-8"),
                    headers=outbound_headers,
                    timeout=timeout_seconds,
                    follow_redirects=False,
                )

        duration_ms = int((time.monotonic() - start) * 1000)
        resp_headers = {k: v for k, v in resp.headers.items()}
        body_bytes = resp.content[:max_response_bytes]
        resp_body = body_bytes.decode("utf-8", errors="replace")
        if 300 <= resp.status_code < 400:
            return (
                False,
                resp.status_code,
                resp_headers,
                resp_body,
                duration_ms,
                f"Redirects are disabled for SSRF protection (HTTP {resp.status_code})",
            )
        success = 200 <= resp.status_code < 300
        err_msg = None if success else f"Destination returned HTTP {resp.status_code}"
        return success, resp.status_code, resp_headers, resp_body, duration_ms, err_msg
    except httpx.TimeoutException:
        duration_ms = int((time.monotonic() - start) * 1000)
        return False, None, None, None, duration_ms, f"Delivery timed out after {timeout_seconds}s"
    except httpx.HTTPError as exc:
        duration_ms = int((time.monotonic() - start) * 1000)
        return False, None, None, None, duration_ms, f"HTTP transport error: {exc}"


async def execute_delivery_attempt(
    db: AsyncSession,
    delivery_id: uuid.UUID,
    *,
    http_client: httpx.AsyncClient | None = None,
    enable_jitter: bool = True,
) -> Delivery | None:
    """Execute one idempotent delivery attempt and schedule retry or dead-letter if failed."""
    settings = get_settings()
    res = await db.execute(select(Delivery).where(Delivery.id == delivery_id))
    delivery = res.scalar_one_or_none()
    if not delivery:
        return None

    if delivery.status in {"succeeded", "dead_letter"}:
        return delivery

    event = (await db.execute(select(Event).where(Event.id == delivery.event_id))).scalar_one()
    endpoint = (
        await db.execute(select(Endpoint).where(Endpoint.id == delivery.endpoint_id))
    ).scalar_one()

    next_attempt_num = delivery.attempt_count + 1
    idempotency_key = f"{delivery.id}:{next_attempt_num}"

    # Ensure idempotency if a worker retries the same job record
    retry_job = (
        await db.execute(select(RetryJob).where(RetryJob.idempotency_key == idempotency_key))
    ).scalar_one_or_none()
    if retry_job and retry_job.status == "completed":
        return delivery

    if retry_job:
        retry_job.status = "running"
        retry_job.started_at = datetime.now(UTC)

    delivery.status = "in_progress"
    await db.flush()

    req_headers: dict[str, str] = {
        "X-HookForge-Event-Id": event.public_id,
        "X-HookForge-Delivery-Id": str(delivery.id),
        "X-HookForge-Attempt": str(next_attempt_num),
    }
    if endpoint.custom_headers:
        for k, v in endpoint.custom_headers.items():
            req_headers[str(k)] = str(v)

    success, status_code, resp_headers, resp_body, duration_ms, err_msg = await perform_http_post(
        destination_url=delivery.destination_url,
        raw_body=event.raw_body,
        headers=req_headers,
        timeout_seconds=endpoint.delivery_timeout_seconds,
        allow_private=settings.ALLOW_PRIVATE_DELIVERY_URLS,
        max_response_bytes=settings.MAX_DELIVERY_RESPONSE_BYTES,
        http_client=http_client,
    )

    attempt = DeliveryAttempt(
        delivery_id=delivery.id,
        attempt_number=next_attempt_num,
        request_headers=sanitize_headers(req_headers),
        response_status=status_code,
        response_headers=resp_headers,
        response_body=resp_body,
        duration_ms=duration_ms,
        success=success,
        error_message=err_msg,
    )
    db.add(attempt)

    now = datetime.now(UTC)
    delivery.attempt_count = next_attempt_num
    delivery.last_http_status = status_code
    delivery.last_error = err_msg

    if retry_job:
        retry_job.status = "completed" if success else "failed"
        retry_job.completed_at = now
        retry_job.error_message = err_msg

    if success:
        delivery.status = "succeeded"
        delivery.next_retry_at = None
        delivery.completed_at = now
        if not delivery.is_replay:
            event.processing_status = "delivered"
            event.delivery_status = "delivered"
        await db.commit()
        return delivery

    # Determine if failure is retryable (network/timeout OR configured retryable HTTP status)
    is_retryable_status = status_code is None or status_code in set(endpoint.retryable_status_codes)
    # SSRF-blocked or permanent 4xx errors (except configured like 408/429) should not retry
    is_ssrf_block = err_msg is not None and err_msg.startswith("SSRF blocked:")
    retries_remaining = next_attempt_num < delivery.max_attempts

    if is_retryable_status and not is_ssrf_block and retries_remaining:
        retry_index = next_attempt_num  # Attempt 1 failed -> index 1 (5s), etc.
        delay = compute_retry_delay(
            endpoint.retry_backoff_seconds, retry_index, jitter=enable_jitter
        )
        delivery.status = "retrying"
        delivery.next_retry_at = now + timedelta(seconds=delay)
        if not delivery.is_replay:
            event.delivery_status = "retrying"
            event.retry_count = next_attempt_num
        await create_retry_job_record(db, delivery, next_attempt_num + 1, delay)
        await db.commit()
        await dispatch_delivery(db, delivery.id, delay_seconds=delay)
    else:
        delivery.status = "dead_letter" if retries_remaining is False else "failed"
        delivery.next_retry_at = None
        delivery.completed_at = now
        if not delivery.is_replay:
            event.processing_status = "failed"
            event.delivery_status = delivery.status
            event.retry_count = max(0, next_attempt_num - 1)
        await db.commit()

    return delivery
