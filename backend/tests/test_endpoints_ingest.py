"""Tests for endpoint management, secret encryption/rotation, and webhook ingestion."""

import hashlib
import hmac
import time

import pytest
from httpx import AsyncClient

from tests.conftest import register_and_get_context


@pytest.mark.asyncio
async def test_endpoint_crud_secret_masking_and_rotation(client: AsyncClient):
    ctx = await register_and_get_context(client, email="ep@hookforge.dev")
    ws_id = ctx["workspace"]["id"]

    # Create endpoint
    create_resp = await client.post(
        "/api/v1/endpoints",
        headers=ctx["headers"],
        json={
            "workspace_id": ws_id,
            "name": "Stripe Payments",
            "description": "Receives payment webhooks",
            "require_timestamp": False,
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    ep = create_resp.json()
    secret_v1 = ep["signing_secret"]
    assert secret_v1.startswith("whsec_")
    assert ep["secret_version"] == 1

    # Normal detail/list responses must NEVER expose signing_secret
    detail_resp = await client.get(f"/api/v1/endpoints/{ep['id']}", headers=ctx["headers"])
    assert detail_resp.status_code == 200
    assert "signing_secret" not in detail_resp.json()
    assert detail_resp.json()["secret_hint"] == f"...{secret_v1[-4:]}"

    # Rotate secret
    rot_resp = await client.post(
        f"/api/v1/endpoints/{ep['id']}/rotate-secret", headers=ctx["headers"]
    )
    assert rot_resp.status_code == 200
    secret_v2 = rot_resp.json()["signing_secret"]
    assert secret_v2 != secret_v1
    assert rot_resp.json()["secret_version"] == 2

    # Generate signed cURL
    curl_resp = await client.post(
        f"/api/v1/endpoints/{ep['id']}/signed-curl",
        headers=ctx["headers"],
        json={"payload": {"event": "invoice.paid"}, "include_timestamp": True},
    )
    assert curl_resp.status_code == 200
    assert "X-HookForge-Signature: sha256=" in curl_resp.json()["curl_command"]
    assert secret_v2 not in curl_resp.json()["curl_command"]


@pytest.mark.asyncio
async def test_ingest_signature_verification_and_replay_protection(client: AsyncClient):
    ctx = await register_and_get_context(client, email="ingest@hookforge.dev")
    ws_id = ctx["workspace"]["id"]

    create_resp = await client.post(
        "/api/v1/endpoints",
        headers=ctx["headers"],
        json={
            "workspace_id": ws_id,
            "name": "Order Events",
            "require_timestamp": True,
            "timestamp_tolerance_seconds": 300,
        },
    )
    ep = create_resp.json()
    secret = ep["signing_secret"]
    public_id = ep["public_id"]

    # Raw bytes with custom spacing (must NOT reserialize JSON)
    raw_body = b'{  "event": "order.created",  "id": 42 }'
    ts = str(int(time.time()))
    signed_payload = f"{ts}.".encode() + raw_body
    sig = "sha256=" + hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()

    # Valid signed event
    ok_resp = await client.post(
        f"/api/v1/ingest/{public_id}",
        content=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-HookForge-Signature": sig,
            "X-HookForge-Timestamp": ts,
            "Authorization": "Bearer secret-sender-token",
        },
    )
    assert ok_resp.status_code == 202, ok_resp.text
    assert ok_resp.json()["event_type"] == "order.created"

    # Invalid signature rejected
    bad_sig_resp = await client.post(
        f"/api/v1/ingest/{public_id}",
        content=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-HookForge-Signature": "sha256=" + ("0" * 64),
            "X-HookForge-Timestamp": ts,
        },
    )
    assert bad_sig_resp.status_code == 401

    # Expired timestamp rejected
    old_ts = str(int(time.time()) - 900)
    old_sig = "sha256=" + hmac.new(
        secret.encode("utf-8"), f"{old_ts}.".encode() + raw_body, hashlib.sha256
    ).hexdigest()
    stale_resp = await client.post(
        f"/api/v1/ingest/{public_id}",
        content=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-HookForge-Signature": old_sig,
            "X-HookForge-Timestamp": old_ts,
        },
    )
    assert stale_resp.status_code == 401

    # Malformed JSON with valid signature returns 400
    bad_json = b"{not valid json"
    bad_json_sig = "sha256=" + hmac.new(
        secret.encode("utf-8"), f"{ts}.".encode() + bad_json, hashlib.sha256
    ).hexdigest()
    malformed_resp = await client.post(
        f"/api/v1/ingest/{public_id}",
        content=bad_json,
        headers={
            "Content-Type": "application/json",
            "X-HookForge-Signature": bad_json_sig,
            "X-HookForge-Timestamp": ts,
        },
    )
    assert malformed_resp.status_code == 400

    # Disabled endpoint rejects ingestion
    await client.patch(
        f"/api/v1/endpoints/{ep['id']}",
        headers=ctx["headers"],
        json={"is_active": False},
    )
    disabled_resp = await client.post(
        f"/api/v1/ingest/{public_id}",
        content=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-HookForge-Signature": sig,
            "X-HookForge-Timestamp": ts,
        },
    )
    assert disabled_resp.status_code == 403


@pytest.mark.asyncio
async def test_endpoint_rejects_ssrf_destination_url(client: AsyncClient):
    ctx = await register_and_get_context(client, email="ssrf@hookforge.dev")
    ws_id = ctx["workspace"]["id"]

    for bad_url in [
        "http://127.0.0.1:8080/hook",
        "http://169.254.169.254/latest/meta-data/",
        "http://localhost:9000/internal",
        "ftp://example.com/file",
    ]:
        resp = await client.post(
            "/api/v1/endpoints",
            headers=ctx["headers"],
            json={"workspace_id": ws_id, "name": "Bad SSRF", "destination_url": bad_url},
        )
        assert resp.status_code == 422, f"Expected 422 for {bad_url}, got {resp.status_code}"
