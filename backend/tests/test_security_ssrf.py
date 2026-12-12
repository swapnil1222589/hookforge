"""Security tests: SSRF, DNS rebinding, redirects, payload limits, and workspace isolation."""

import hashlib
import hmac
import socket

import httpx
import pytest
from app.middleware.rate_limit import InMemoryRateLimiter
from app.security.ssrf import SSRFProtectionError, is_ip_blocked, validate_destination_url
from app.services.delivery_engine import perform_http_post
from httpx import AsyncClient

from tests.conftest import register_and_get_context


def test_ssrf_blocks_private_loopback_link_local_and_metadata_ips():
    blocked = [
        "127.0.0.1",
        "10.0.0.1",
        "172.16.5.4",
        "192.168.1.100",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",
        "::1",
        "fe80::1",
        "fc00::1",
        "::ffff:127.0.0.1",
    ]
    for ip in blocked:
        assert is_ip_blocked(ip) is True, f"Expected {ip} to be blocked"

    assert is_ip_blocked("93.184.216.34") is False


def test_ssrf_blocks_dns_rebinding_to_internal_ip(monkeypatch):
    def fake_getaddrinfo(host, port, type=0):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    with pytest.raises(SSRFProtectionError):
        validate_destination_url("https://rebind.attacker.example/hook", allow_private=False)


def test_ssrf_allows_public_ip_resolution(monkeypatch):
    def fake_getaddrinfo(host, port, type=0):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    validated = validate_destination_url("https://hooks.example.com/webhook", allow_private=False)
    assert validated.resolved_ip == "93.184.216.34"
    assert validated.hostname == "hooks.example.com"


@pytest.mark.asyncio
async def test_delivery_blocks_http_redirects():
    def redirect_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/admin"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(redirect_handler)) as mock_http:
        success, status_code, _, _, _, err = await perform_http_post(
            destination_url="https://hooks.example.com/redirect",
            raw_body='{"ok":true}',
            headers={},
            timeout_seconds=5.0,
            allow_private=False,
            max_response_bytes=4096,
            http_client=mock_http,
        )
    assert success is False
    assert status_code == 302
    assert err is not None and "Redirects are disabled" in err


@pytest.mark.asyncio
async def test_ingest_rejects_oversized_payload(client: AsyncClient):
    ctx = await register_and_get_context(client, email="size@hookforge.dev")
    ep = (
        await client.post(
            "/api/v1/endpoints",
            headers=ctx["headers"],
            json={"workspace_id": ctx["workspace"]["id"], "name": "Size Guard"},
        )
    ).json()

    oversized = b'{"data":"' + (b"x" * 1_100_000) + b'"}'
    sig = "sha256=" + hmac.new(
        ep["signing_secret"].encode("utf-8"), oversized, hashlib.sha256
    ).hexdigest()
    resp = await client.post(
        f"/api/v1/ingest/{ep['public_id']}",
        content=oversized,
        headers={"Content-Type": "application/json", "X-HookForge-Signature": sig},
    )
    assert resp.status_code == 413


@pytest.mark.asyncio
async def test_cross_workspace_event_and_endpoint_isolation(client: AsyncClient):
    user_a = await register_and_get_context(client, email="a@hookforge.dev")
    user_b = await register_and_get_context(client, email="b@hookforge.dev")

    ep_a = (
        await client.post(
            "/api/v1/endpoints",
            headers=user_a["headers"],
            json={"workspace_id": user_a["workspace"]["id"], "name": "A Hook"},
        )
    ).json()

    # User B cannot read or delete User A's endpoint
    assert (
        await client.get(f"/api/v1/endpoints/{ep_a['id']}", headers=user_b["headers"])
    ).status_code == 403
    assert (
        await client.delete(f"/api/v1/endpoints/{ep_a['id']}", headers=user_b["headers"])
    ).status_code == 403


def test_rate_limiter_enforces_window():
    limiter = InMemoryRateLimiter(max_requests=3, window_seconds=60)
    assert limiter.allow("ip:1")[0] is True
    assert limiter.allow("ip:1")[0] is True
    assert limiter.allow("ip:1")[0] is True
    allowed, retry_after = limiter.allow("ip:1")
    assert allowed is False
    assert retry_after >= 1
