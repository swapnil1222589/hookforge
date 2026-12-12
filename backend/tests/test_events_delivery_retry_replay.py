"""Tests for event storage, inspection, delivery engine, retries, replay, and analytics."""

import hashlib
import hmac
import uuid

import httpx
import pytest
from app.models.event import RetryJob
from app.services.delivery_engine import compute_retry_delay, execute_delivery_attempt
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import register_and_get_context


def _sign(secret: str, raw_body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


@pytest.mark.asyncio
async def test_event_inspection_filtering_and_sanitization(client: AsyncClient):
    ctx = await register_and_get_context(client, email="events@hookforge.dev")
    ws_id = ctx["workspace"]["id"]

    ep = (
        await client.post(
            "/api/v1/endpoints",
            headers=ctx["headers"],
            json={"workspace_id": ws_id, "name": "Inspector Hook"},
        )
    ).json()

    body1 = b'{"event":"invoice.paid","amount":1999}'
    body2 = b'{"event":"customer.created","plan":"pro"}'

    r1 = await client.post(
        f"/api/v1/ingest/{ep['public_id']}",
        content=body1,
        headers={
            "Content-Type": "application/json",
            "X-HookForge-Signature": _sign(ep["signing_secret"], body1),
            "Authorization": "Bearer super-secret-should-redact",
        },
    )
    assert r1.status_code == 202
    ev1_id = r1.json()["id"]

    r2 = await client.post(
        f"/api/v1/ingest/{ep['public_id']}",
        content=body2,
        headers={
            "Content-Type": "application/json",
            "X-HookForge-Signature": _sign(ep["signing_secret"], body2),
        },
    )
    assert r2.status_code == 202

    # Filter & search events
    list_resp = await client.get(
        f"/api/v1/events?workspace_id={ws_id}&search=invoice",
        headers=ctx["headers"],
    )
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    assert list_resp.json()["items"][0]["event_type"] == "invoice.paid"

    # Detail inspection verifies sensitive header redaction
    detail_resp = await client.get(f"/api/v1/events/{ev1_id}", headers=ctx["headers"])
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["payload_json"]["amount"] == 1999
    assert detail["headers"]["authorization"] == "[REDACTED]"


@pytest.mark.asyncio
async def test_delivery_retries_dead_letter_manual_retry_and_replay(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch,
):
    # Prevent inline delivery during ingest so we control HTTP transport deterministically
    from app.services import dispatcher

    dispatched_ids: list[uuid.UUID] = []

    async def capture_dispatch(db, delivery_id, delay_seconds=0):
        dispatched_ids.append(delivery_id)

    monkeypatch.setattr("app.api.v1.ingest.dispatch_delivery", capture_dispatch)
    monkeypatch.setattr("app.api.v1.events.dispatch_delivery", capture_dispatch)
    monkeypatch.setattr("app.api.v1.deliveries.dispatch_delivery", capture_dispatch)
    monkeypatch.setattr(dispatcher, "dispatch_delivery", capture_dispatch)
    monkeypatch.setattr("app.services.delivery_engine.dispatch_delivery", capture_dispatch)

    ctx = await register_and_get_context(client, email="delivery@hookforge.dev")
    ws_id = ctx["workspace"]["id"]

    ep = (
        await client.post(
            "/api/v1/endpoints",
            headers=ctx["headers"],
            json={
                "workspace_id": ws_id,
                "name": "Orders Target",
                "destination_url": "https://hooks.example.com/orders",
                "max_retries": 2,
                "retry_backoff_seconds": [0, 5, 30],
            },
        )
    ).json()

    ep_replay_target = (
        await client.post(
            "/api/v1/endpoints",
            headers=ctx["headers"],
            json={
                "workspace_id": ws_id,
                "name": "Shadow Replay Target",
                "destination_url": "https://hooks.example.com/shadow",
            },
        )
    ).json()

    body = b'{"event":"order.shipped","order_id":"ord_123"}'
    ingest_resp = await client.post(
        f"/api/v1/ingest/{ep['public_id']}",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-HookForge-Signature": _sign(ep["signing_secret"], body),
        },
    )
    assert ingest_resp.status_code == 202
    event_id = ingest_resp.json()["id"]
    delivery_id = uuid.UUID(ingest_resp.json()["delivery_id"])

    # Simulate 2 consecutive 503 failures then dead-letter on 3rd 503
    def fail_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="upstream unavailable")

    async with httpx.AsyncClient(transport=httpx.MockTransport(fail_handler)) as mock_http:
        d1 = await execute_delivery_attempt(
            db_session, delivery_id, http_client=mock_http, enable_jitter=False
        )
        assert d1 is not None and d1.status == "retrying"
        assert d1.attempt_count == 1

        d2 = await execute_delivery_attempt(
            db_session, delivery_id, http_client=mock_http, enable_jitter=False
        )
        assert d2 is not None and d2.status == "retrying"
        assert d2.attempt_count == 2

        d3 = await execute_delivery_attempt(
            db_session, delivery_id, http_client=mock_http, enable_jitter=False
        )
        assert d3 is not None and d3.status == "dead_letter"
        assert d3.attempt_count == 3

    # Verify RetryJobs were created with idempotency keys
    jobs = (
        await db_session.execute(select(RetryJob).where(RetryJob.delivery_id == delivery_id))
    ).scalars().all()
    assert len(jobs) == 2

    # Manual retry now succeeds with 200 OK
    manual_resp = await client.post(
        f"/api/v1/deliveries/{delivery_id}/retry",
        headers=ctx["headers"],
    )
    assert manual_resp.status_code == 202

    def ok_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"received": True})

    async with httpx.AsyncClient(transport=httpx.MockTransport(ok_handler)) as mock_http:
        d4 = await execute_delivery_attempt(
            db_session, delivery_id, http_client=mock_http, enable_jitter=False
        )
        assert d4 is not None and d4.status == "succeeded"
        assert d4.attempt_count == 4

    # Permanent 400 client error must NOT retry
    body_perm = b'{"event":"order.bad"}'
    ing_perm = await client.post(
        f"/api/v1/ingest/{ep['public_id']}",
        content=body_perm,
        headers={
            "Content-Type": "application/json",
            "X-HookForge-Signature": _sign(ep["signing_secret"], body_perm),
        },
    )
    perm_delivery_id = uuid.UUID(ing_perm.json()["delivery_id"])

    def bad_req_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, text="bad payload")

    async with httpx.AsyncClient(transport=httpx.MockTransport(bad_req_handler)) as mock_http:
        dp = await execute_delivery_attempt(
            db_session, perm_delivery_id, http_client=mock_http, enable_jitter=False
        )
        assert dp is not None and dp.status == "failed"
        assert dp.attempt_count == 1

    # Replay event to Shadow Replay Target
    replay_resp = await client.post(
        f"/api/v1/events/{event_id}/replay",
        headers=ctx["headers"],
        json={"destination_endpoint_id": ep_replay_target["id"]},
    )
    assert replay_resp.status_code == 202
    replay_delivery = replay_resp.json()["delivery"]
    assert replay_delivery["is_replay"] is True
    assert replay_delivery["replay_source_event_id"] == event_id

    replays_list = await client.get(
        f"/api/v1/events/{event_id}/replays", headers=ctx["headers"]
    )
    assert replays_list.status_code == 200
    assert len(replays_list.json()) == 1

    # Analytics endpoint reflects real DB records
    analytics_resp = await client.get(
        f"/api/v1/analytics/overview?workspace_id={ws_id}&days=7",
        headers=ctx["headers"],
    )
    assert analytics_resp.status_code == 200
    stats = analytics_resp.json()
    assert stats["total_events"] == 2
    assert stats["successful_deliveries"] == 1
    assert stats["failed_deliveries"] == 1
    assert len(stats["active_endpoints"]) >= 1


def test_compute_retry_delay_schedule():
    schedule = [0, 5, 30, 120, 600]
    assert compute_retry_delay(schedule, 0, jitter=False) == 0
    assert compute_retry_delay(schedule, 1, jitter=False) == 5
    assert compute_retry_delay(schedule, 2, jitter=False) == 30
    assert compute_retry_delay(schedule, 3, jitter=False) == 120
    assert compute_retry_delay(schedule, 4, jitter=False) == 600
    # Jitter stays within +/- 20%
    for _ in range(25):
        val = compute_retry_delay(schedule, 2, jitter=True)
        assert 24 <= val <= 36
