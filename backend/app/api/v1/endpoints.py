"""Webhook endpoint CRUD, secret rotation, and cURL generator APIs."""

import json
import secrets
import time
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthPrincipal, get_auth_principal, resolve_workspace_context
from app.core.config import get_settings
from app.core.database import get_db
from app.models.endpoint import Endpoint, EndpointSecret
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.endpoint import (
    EndpointCreate,
    EndpointCreateResponse,
    EndpointResponse,
    EndpointUpdate,
    SecretRotateResponse,
    SignedTestCurlRequest,
    SignedTestCurlResponse,
)
from app.security.crypto import decrypt_secret, encrypt_secret, generate_signing_secret
from app.security.hmac_sig import compute_signature
from app.security.ssrf import SSRFProtectionError, validate_destination_url
from app.services.audit import record_audit_log

router = APIRouter(prefix="/endpoints", tags=["endpoints"])


def _build_ingest_url(public_id: str) -> str:
    settings = get_settings()
    base = settings.PUBLIC_BASE_URL.rstrip("/")
    return f"{base}{settings.API_V1_PREFIX}/ingest/{public_id}"


def _to_endpoint_response(
    endpoint: Endpoint, active_secret: EndpointSecret | None
) -> EndpointResponse:
    return EndpointResponse(
        id=endpoint.id,
        public_id=endpoint.public_id,
        workspace_id=endpoint.workspace_id,
        name=endpoint.name,
        description=endpoint.description,
        destination_url=endpoint.destination_url,
        custom_headers=endpoint.custom_headers,
        is_active=endpoint.is_active,
        require_timestamp=endpoint.require_timestamp,
        timestamp_tolerance_seconds=endpoint.timestamp_tolerance_seconds,
        max_retries=endpoint.max_retries,
        retry_backoff_seconds=endpoint.retry_backoff_seconds,
        retryable_status_codes=endpoint.retryable_status_codes,
        delivery_timeout_seconds=endpoint.delivery_timeout_seconds,
        ingest_url=_build_ingest_url(endpoint.public_id),
        secret_hint=active_secret.secret_hint if active_secret else None,
        secret_version=active_secret.version if active_secret else None,
        created_at=endpoint.created_at,
        updated_at=endpoint.updated_at,
    )


async def _get_endpoint_or_404(db: AsyncSession, endpoint_id: uuid.UUID) -> Endpoint:
    res = await db.execute(
        select(Endpoint).where(Endpoint.id == endpoint_id, Endpoint.deleted_at.is_(None))
    )
    endpoint = res.scalar_one_or_none()
    if not endpoint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Endpoint not found")
    return endpoint


async def _get_active_secret(db: AsyncSession, endpoint_id: uuid.UUID) -> EndpointSecret | None:
    res = await db.execute(
        select(EndpointSecret)
        .where(EndpointSecret.endpoint_id == endpoint_id, EndpointSecret.is_active.is_(True))
        .order_by(EndpointSecret.version.desc())
    )
    return res.scalars().first()


def _validate_destination_or_422(url: str | None) -> str | None:
    if url is None or not url.strip():
        return None
    settings = get_settings()
    try:
        validate_destination_url(
            url.strip(),
            allow_private=settings.ALLOW_PRIVATE_DELIVERY_URLS,
            resolve_dns=False,  # DNS is checked at delivery time
        )
    except SSRFProtectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    return url.strip()


@router.get(
    "",
    response_model=PaginatedResponse[EndpointResponse],
    summary="List endpoints in a workspace",
)
async def list_endpoints(
    workspace_id: uuid.UUID = Query(...),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[EndpointResponse]:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="viewer")

    filters = [Endpoint.workspace_id == ctx.workspace.id, Endpoint.deleted_at.is_(None)]
    if search:
        term = f"%{search.strip()}%"
        filters.append(Endpoint.name.ilike(term) | Endpoint.public_id.ilike(term))

    count_stmt = select(func.count()).select_from(Endpoint).where(*filters)
    total = (await db.execute(count_stmt)).scalar_one()
    stmt = (
        select(Endpoint)
        .where(*filters)
        .order_by(Endpoint.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    endpoints = (await db.execute(stmt)).scalars().all()

    items: list[EndpointResponse] = []
    for ep in endpoints:
        sec = await _get_active_secret(db, ep.id)
        items.append(_to_endpoint_response(ep, sec))

    pages = max(1, (total + page_size - 1) // page_size)
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size, pages=pages)


@router.post(
    "",
    response_model=EndpointCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a webhook endpoint (returns signing secret once)",
)
async def create_endpoint(
    payload: EndpointCreate,
    request: Request,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> EndpointCreateResponse:
    ctx = await resolve_workspace_context(payload.workspace_id, principal, db, min_role="developer")
    dest_url = _validate_destination_or_422(payload.destination_url)

    public_id = f"ep_{secrets.token_hex(12)}"
    endpoint = Endpoint(
        public_id=public_id,
        workspace_id=ctx.workspace.id,
        name=payload.name.strip(),
        description=payload.description,
        destination_url=dest_url,
        custom_headers=payload.custom_headers,
        is_active=payload.is_active,
        require_timestamp=payload.require_timestamp,
        timestamp_tolerance_seconds=payload.timestamp_tolerance_seconds,
        max_retries=payload.max_retries,
        retry_backoff_seconds=payload.retry_backoff_seconds,
        retryable_status_codes=payload.retryable_status_codes,
        delivery_timeout_seconds=payload.delivery_timeout_seconds,
        created_by_id=principal.user_id,
    )
    db.add(endpoint)
    await db.flush()

    plaintext_secret = generate_signing_secret()
    enc_secret, wrapped_dek, hint = encrypt_secret(plaintext_secret)
    secret_row = EndpointSecret(
        endpoint_id=endpoint.id,
        encrypted_secret=enc_secret,
        wrapped_dek=wrapped_dek,
        secret_hint=hint,
        version=1,
        is_active=True,
    )
    db.add(secret_row)

    await record_audit_log(
        db,
        action="endpoint.created",
        resource_type="endpoint",
        resource_id=str(endpoint.id),
        workspace_id=ctx.workspace.id,
        actor_user_id=principal.user_id,
        actor_type=principal.actor_type,
        ip_address=request.client.host if request.client else None,
        details={"public_id": public_id, "name": endpoint.name},
    )
    await db.commit()
    await db.refresh(endpoint)
    await db.refresh(secret_row)

    base = _to_endpoint_response(endpoint, secret_row)
    return EndpointCreateResponse(**base.model_dump(), signing_secret=plaintext_secret)


@router.get("/{endpoint_id}", response_model=EndpointResponse, summary="Get endpoint details")
async def get_endpoint(
    endpoint_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> EndpointResponse:
    endpoint = await _get_endpoint_or_404(db, endpoint_id)
    await resolve_workspace_context(endpoint.workspace_id, principal, db, min_role="viewer")
    sec = await _get_active_secret(db, endpoint.id)
    return _to_endpoint_response(endpoint, sec)


@router.patch("/{endpoint_id}", response_model=EndpointResponse, summary="Update an endpoint")
async def update_endpoint(
    endpoint_id: uuid.UUID,
    payload: EndpointUpdate,
    request: Request,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> EndpointResponse:
    endpoint = await _get_endpoint_or_404(db, endpoint_id)
    ctx = await resolve_workspace_context(
        endpoint.workspace_id, principal, db, min_role="developer"
    )

    data = payload.model_dump(exclude_unset=True)
    if "destination_url" in data:
        data["destination_url"] = _validate_destination_or_422(data["destination_url"])
    if "name" in data and data["name"] is not None:
        data["name"] = data["name"].strip()

    for field, value in data.items():
        setattr(endpoint, field, value)

    await record_audit_log(
        db,
        action="endpoint.updated",
        resource_type="endpoint",
        resource_id=str(endpoint.id),
        workspace_id=ctx.workspace.id,
        actor_user_id=principal.user_id,
        actor_type=principal.actor_type,
        ip_address=request.client.host if request.client else None,
        details={"updated_fields": list(data.keys())},
    )
    await db.commit()
    await db.refresh(endpoint)
    sec = await _get_active_secret(db, endpoint.id)
    return _to_endpoint_response(endpoint, sec)


@router.post(
    "/{endpoint_id}/rotate-secret",
    response_model=SecretRotateResponse,
    summary="Rotate endpoint signing secret (new secret returned once)",
)
async def rotate_endpoint_secret(
    endpoint_id: uuid.UUID,
    request: Request,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> SecretRotateResponse:
    endpoint = await _get_endpoint_or_404(db, endpoint_id)
    ctx = await resolve_workspace_context(
        endpoint.workspace_id, principal, db, min_role="developer"
    )

    now = datetime.now(UTC)
    existing_res = await db.execute(
        select(EndpointSecret)
        .where(EndpointSecret.endpoint_id == endpoint.id)
        .order_by(EndpointSecret.version.desc())
    )
    existing_secrets = existing_res.scalars().all()
    next_version = (existing_secrets[0].version + 1) if existing_secrets else 1
    for old in existing_secrets:
        if old.is_active:
            old.is_active = False
            old.rotated_at = now

    plaintext_secret = generate_signing_secret()
    enc_secret, wrapped_dek, hint = encrypt_secret(plaintext_secret)
    new_secret = EndpointSecret(
        endpoint_id=endpoint.id,
        encrypted_secret=enc_secret,
        wrapped_dek=wrapped_dek,
        secret_hint=hint,
        version=next_version,
        is_active=True,
    )
    db.add(new_secret)

    await record_audit_log(
        db,
        action="endpoint.secret_rotated",
        resource_type="endpoint",
        resource_id=str(endpoint.id),
        workspace_id=ctx.workspace.id,
        actor_user_id=principal.user_id,
        actor_type=principal.actor_type,
        ip_address=request.client.host if request.client else None,
        details={"version": next_version},
    )
    await db.commit()

    return SecretRotateResponse(
        endpoint_id=endpoint.id,
        public_id=endpoint.public_id,
        secret_hint=hint,
        secret_version=next_version,
        signing_secret=plaintext_secret,
        rotated_at=now,
    )


@router.delete("/{endpoint_id}", response_model=MessageResponse, summary="Soft-delete an endpoint")
async def delete_endpoint(
    endpoint_id: uuid.UUID,
    request: Request,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    endpoint = await _get_endpoint_or_404(db, endpoint_id)
    ctx = await resolve_workspace_context(endpoint.workspace_id, principal, db, min_role="admin")
    endpoint.deleted_at = datetime.now(UTC)
    endpoint.is_active = False

    await record_audit_log(
        db,
        action="endpoint.deleted",
        resource_type="endpoint",
        resource_id=str(endpoint.id),
        workspace_id=ctx.workspace.id,
        actor_user_id=principal.user_id,
        actor_type=principal.actor_type,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    return MessageResponse(message="Endpoint deleted")


@router.post(
    "/{endpoint_id}/signed-curl",
    response_model=SignedTestCurlResponse,
    summary="Generate a signed example payload and cURL command without exposing the secret",
)
async def generate_signed_curl(
    endpoint_id: uuid.UUID,
    payload: SignedTestCurlRequest,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> SignedTestCurlResponse:
    endpoint = await _get_endpoint_or_404(db, endpoint_id)
    await resolve_workspace_context(endpoint.workspace_id, principal, db, min_role="developer")
    sec = await _get_active_secret(db, endpoint.id)
    if not sec:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Endpoint has no active signing secret"
        )

    plaintext_secret = decrypt_secret(sec.encrypted_secret, sec.wrapped_dek)
    body_str = json.dumps(payload.payload, separators=(",", ":"))
    ts = int(time.time()) if (payload.include_timestamp or endpoint.require_timestamp) else None
    signature = compute_signature(plaintext_secret, body_str.encode("utf-8"), timestamp=ts)
    ingest_url = _build_ingest_url(endpoint.public_id)

    ts_header = f' \\\n  -H "X-HookForge-Timestamp: {ts}"' if ts is not None else ""
    escaped_body = body_str.replace("'", "'\"'\"'")
    curl_cmd = (
        f'curl -X POST "{ingest_url}" \\\n'
        f'  -H "Content-Type: application/json"{ts_header} \\\n'
        f'  -H "X-HookForge-Signature: {signature}" \\\n'
        f"  --data '{escaped_body}'"
    )
    return SignedTestCurlResponse(
        ingest_url=ingest_url,
        signature=signature,
        timestamp=ts,
        payload_json=body_str,
        curl_command=curl_cmd,
    )
