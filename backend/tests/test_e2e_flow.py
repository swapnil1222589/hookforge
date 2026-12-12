"""Full end-to-end backend lifecycle test matching Definition of Done."""

import hashlib
import hmac
import time
import uuid

import httpx
import pytest
from app.services.delivery_engine import execute_delivery_attempt
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_full_end_to_end_hookforge_lifecycle(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch,
):
    # Control delivery timing explicitly for deterministic failure -> retry -> replay verification
    async def noop_dispatch(db, delivery_id, delay_seconds=0):
        return None

    monkeypatch.setattr("app.api.v1.ingest.dispatch_delivery", noop_dispatch)
    monkeypatch.setattr("app.api.v1.events.dispatch_delivery", noop_dispatch)
    monkeypatch.setattr("app.services.delivery_engine.dispatch_delivery", noop_dispatch)

    # 1. Register & login
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "e2e@hookforge.dev",
            "full_name": "E2E Architect",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # 2. Create workspace
    ws = (
        await client.post(
            "/api/v1/workspaces",
            headers=headers,
            json={"name": "E2E Production", "retention_days": 60},
        )
    ).json()

    # 3. Create endpoint with destination URL
    ep = (
        await client.post(
            "/api/v1/endpoints",
            headers=headers,
            json={
                "workspace_id": ws["id"],
                "name": "Payment Gateway",
                "destination_url": "https://hooks.example.com/payments",
                "require_timestamp": True,
                "max_retries": 3,
            },
        )
    ).json()

    # 4. Send signed event
    raw_body = b'{"event":"payment.captured","amount":9900}'
    ts = str(int(time.time()))
    sig = "sha256=" + hmac.new(
        ep["signing_secret"].encode("utf-8"),
        f"{ts}.".encode() + raw_body,
        hashlib.sha256,
    ).hexdigest()

    ing = await client.post(
        f"/api/v1/ingest/{ep['public_id']}",
        content=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-HookForge-Signature": sig,
            "X-HookForge-Timestamp": ts,
        },
    )
    assert ing.status_code == 202
    event_id = ing.json()["id"]
    delivery_id = uuid.UUID(ing.json()["delivery_id"])

    # 5. Simulate failure then retry success
    def fail_once(req: httpx.Request) -> httpx.Response:
        return httpx.Response(502, text="bad gateway")

    async with httpx.AsyncClient(transport=httpx.MockTransport(fail_once)) as mock_fail:
        d1 = await execute_delivery_attempt(
            db_session, delivery_id, http_client=mock_fail, enable_jitter=False
        )
        assert d1 is not None and d1.status == "retrying"

    def succeed(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": True})

    async with httpx.AsyncClient(transport=httpx.MockTransport(succeed)) as mock_ok:
        d2 = await execute_delivery_attempt(
            db_session, delivery_id, http_client=mock_ok, enable_jitter=False
        )
        assert d2 is not None and d2.status == "succeeded"

    # 6. Inspect event
    ev_detail = (await client.get(f"/api/v1/events/{event_id}", headers=headers)).json()
    assert ev_detail["signature_valid"] is True
    assert ev_detail["delivery_status"] == "delivered"
    assert len(ev_detail["deliveries"][0]["attempts"]) == 2

    # 7. Replay event
    rep = await client.post(
        f"/api/v1/events/{event_id}/replay",
        headers=headers,
        json={"destination_endpoint_id": ep["id"]},
    )
    assert rep.status_code == 202
    replay_delivery_id = uuid.UUID(rep.json()["delivery"]["id"])
    async with httpx.AsyncClient(transport=httpx.MockTransport(succeed)) as mock_ok:
        d_rep = await execute_delivery_attempt(
            db_session, replay_delivery_id, http_client=mock_ok, enable_jitter=False
        )
        assert d_rep is not None and d_rep.status == "succeeded"
        assert d_rep.is_replay is True

    # 8. Verify analytics reflect real counts
    an = (
        await client.get(f"/api/v1/analytics/overview?workspace_id={ws['id']}", headers=headers)
    ).json()
    assert an["total_events"] == 1
    assert an["successful_deliveries"] == 2
    assert an["delivery_success_rate"] == 100.0
