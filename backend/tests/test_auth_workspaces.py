"""Tests for authentication, token rotation, workspaces, RBAC, and API keys."""

import pytest
from httpx import AsyncClient

from tests.conftest import register_and_get_context


@pytest.mark.asyncio
async def test_register_login_profile_and_password_reset(client: AsyncClient):
    ctx = await register_and_get_context(client, email="dev@hookforge.dev")
    assert ctx["user"]["email"] == "dev@hookforge.dev"
    assert ctx["workspace"]["role"] == "owner"

    # Login
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "dev@hookforge.dev", "password": "StrongPass123!"},
    )
    assert login_resp.status_code == 200
    assert "access_token" in login_resp.json()

    # Profile update
    patch_resp = await client.patch(
        "/api/v1/auth/me",
        headers=ctx["headers"],
        json={"full_name": "Alice Updated"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["full_name"] == "Alice Updated"

    # Password reset flow
    reset_req = await client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "dev@hookforge.dev"},
    )
    assert reset_req.status_code == 200
    reset_token = reset_req.json()["debug_reset_token"]
    assert reset_token

    confirm = await client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": reset_token, "new_password": "NewStrongPass456!"},
    )
    assert confirm.status_code == 200

    # Old password rejected, new password accepted
    old_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "dev@hookforge.dev", "password": "StrongPass123!"},
    )
    assert old_login.status_code == 401

    new_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "dev@hookforge.dev", "password": "NewStrongPass456!"},
    )
    assert new_login.status_code == 200


@pytest.mark.asyncio
async def test_refresh_token_rotation_and_reuse_detection(client: AsyncClient):
    ctx = await register_and_get_context(client, email="rotator@hookforge.dev")
    rt1 = ctx["tokens"]["refresh_token"]

    # First rotation succeeds
    r1 = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert r1.status_code == 200
    rt2 = r1.json()["refresh_token"]
    assert rt2 != rt1

    # Reusing already-rotated rt1 triggers family revocation
    reuse = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert reuse.status_code == 401

    # Even rt2 is now revoked because family was compromised
    after_reuse = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt2})
    assert after_reuse.status_code == 401


@pytest.mark.asyncio
async def test_workspace_rbac_and_isolation(client: AsyncClient):
    owner = await register_and_get_context(
        client, email="owner@hookforge.dev", full_name="Owner One"
    )
    viewer = await register_and_get_context(
        client, email="viewer@hookforge.dev", full_name="Viewer Two"
    )
    outsider = await register_and_get_context(
        client, email="outsider@hookforge.dev", full_name="Outsider Three"
    )

    ws_id = owner["workspace"]["id"]

    # Add viewer to owner's workspace
    add_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        headers=owner["headers"],
        json={"email": "viewer@hookforge.dev", "role": "viewer"},
    )
    assert add_resp.status_code == 201

    # Viewer can read workspace
    get_resp = await client.get(f"/api/v1/workspaces/{ws_id}", headers=viewer["headers"])
    assert get_resp.status_code == 200
    assert get_resp.json()["role"] == "viewer"

    # Viewer cannot update workspace or create API keys (requires admin)
    patch_resp = await client.patch(
        f"/api/v1/workspaces/{ws_id}",
        headers=viewer["headers"],
        json={"name": "Hijacked"},
    )
    assert patch_resp.status_code == 403

    # Outsider cannot even view workspace
    outsider_get = await client.get(f"/api/v1/workspaces/{ws_id}", headers=outsider["headers"])
    assert outsider_get.status_code == 403


@pytest.mark.asyncio
async def test_workspace_api_keys_and_revocation(client: AsyncClient):
    owner = await register_and_get_context(client, email="keys@hookforge.dev")
    ws_id = owner["workspace"]["id"]

    create_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/api-keys",
        headers=owner["headers"],
        json={"name": "CI Key", "role": "developer", "scopes": ["endpoints:read"]},
    )
    assert create_resp.status_code == 201
    key_data = create_resp.json()
    plaintext = key_data["plaintext_key"]
    assert plaintext.startswith("hf_live_")

    # Use API key to access workspace
    ws_resp = await client.get(f"/api/v1/workspaces/{ws_id}", headers={"X-API-Key": plaintext})
    assert ws_resp.status_code == 200

    # Revoke key
    del_resp = await client.delete(
        f"/api/v1/workspaces/{ws_id}/api-keys/{key_data['id']}",
        headers=owner["headers"],
    )
    assert del_resp.status_code == 200

    # Revoked key rejected
    after_revoke = await client.get(
        f"/api/v1/workspaces/{ws_id}", headers={"X-API-Key": plaintext}
    )
    assert after_revoke.status_code == 401
