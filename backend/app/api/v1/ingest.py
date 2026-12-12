"""Webhook ingestion endpoint (raw byte HMAC verification + persistence + delivery enqueue)."""

import json
import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.models.endpoint import Endpoint, EndpointSecret
from app.models.event import Delivery, Event
from app.security.crypto import decrypt_secret
from app.security.hmac_sig import SignatureVerificationError, verify_signature
from app.security.sanitizer import sanitize_headers
from app.services.dispatcher import dispatch_delivery

router = APIRouter(prefix="/ingest", tags=["ingest"])


def _extract_event_type(payload: object, headers: dict[str, str]) -> str:
    for key in ("x-event-type", "x-hookforge-event"):
        for hk, hv in headers.items():
            if hk.lower() == key and hv.strip():
                return hv.strip()[:120]
    if isinstance(payload, dict):
        for field in ("event", "type", "event_type"):
            val = payload.get(field)
            if isinstance(val, str) and val.strip():
                return val.strip()[:120]
    return "webhook.received"


@router.post(
    "/{endpoint_id}",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Ingest and verify an incoming webhook event",
)
async def ingest_webhook(
    endpoint_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Response:
    settings = get_settings()

    # Lookup endpoint by public_id or UUID
    stmt = select(Endpoint).where(Endpoint.deleted_at.is_(None))
    try:
        parsed_uuid = uuid.UUID(endpoint_id)
        stmt = stmt.where((Endpoint.public_id == endpoint_id) | (Endpoint.id == parsed_uuid))
    except ValueError:
        stmt = stmt.where(Endpoint.public_id == endpoint_id)

    endpoint = (await db.execute(stmt)).scalar_one_or_none()
    if not endpoint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Endpoint not found")

    if not endpoint.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Webhook endpoint is currently disabled",
        )

    # Check declared Content-Length before reading
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > settings.MAX_INGEST_PAYLOAD_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail=f"Payload exceeds maximum size ({settings.MAX_INGEST_PAYLOAD_BYTES} B)",
                )
        except ValueError:
            pass

    raw_bytes = await request.body()
    if len(raw_bytes) > settings.MAX_INGEST_PAYLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Payload exceeds maximum size ({settings.MAX_INGEST_PAYLOAD_BYTES} B)",
        )

    sec_res = await db.execute(
        select(EndpointSecret)
        .where(EndpointSecret.endpoint_id == endpoint.id, EndpointSecret.is_active.is_(True))
        .order_by(EndpointSecret.version.desc())
    )
    active_secret = sec_res.scalars().first()
    if not active_secret:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Endpoint has no active signing secret",
        )

    plaintext_secret = decrypt_secret(active_secret.encrypted_secret, active_secret.wrapped_dek)
    sig_header = request.headers.get("x-hookforge-signature")
    ts_header = request.headers.get("x-hookforge-timestamp")
    sanitized_hdrs = sanitize_headers(dict(request.headers))
    raw_text = raw_bytes.decode("utf-8", errors="replace")
    client_ip = request.client.host if request.client else None
    event_public_id = f"evt_{secrets.token_hex(12)}"

    # Verify HMAC over exact raw bytes BEFORE JSON parsing
    try:
        verify_signature(
            plaintext_secret,
            raw_bytes,
            sig_header,
            timestamp_header=ts_header,
            require_timestamp=endpoint.require_timestamp,
            tolerance_seconds=endpoint.timestamp_tolerance_seconds,
        )
    except SignatureVerificationError as exc:
        rejected_event = Event(
            public_id=event_public_id,
            workspace_id=endpoint.workspace_id,
            endpoint_id=endpoint.id,
            event_type=_extract_event_type(None, sanitized_hdrs),
            raw_body=raw_text,
            payload_json=None,
            payload_size_bytes=len(raw_bytes),
            headers=sanitized_hdrs,
            signature_valid=False,
            signature_error=str(exc),
            processing_status="rejected",
            delivery_status="skipped",
            source_ip=client_ip,
        )
        db.add(rejected_event)
        await db.commit()
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": str(exc), "event_id": event_public_id},
        )

    # Parse JSON payload after signature verification
    try:
        parsed_json = json.loads(raw_bytes.decode("utf-8"))
        if not isinstance(parsed_json, (dict, list)):
            raise ValueError("JSON payload must be an object or array")
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        malformed_event = Event(
            public_id=event_public_id,
            workspace_id=endpoint.workspace_id,
            endpoint_id=endpoint.id,
            event_type="webhook.malformed",
            raw_body=raw_text,
            payload_json=None,
            payload_size_bytes=len(raw_bytes),
            headers=sanitized_hdrs,
            signature_valid=True,
            signature_error=None,
            processing_status="malformed",
            delivery_status="skipped",
            source_ip=client_ip,
        )
        db.add(malformed_event)
        await db.commit()
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": f"Malformed JSON payload: {exc}", "event_id": event_public_id},
        )

    event_type = _extract_event_type(parsed_json, sanitized_hdrs)
    has_destination = bool(endpoint.destination_url)

    event = Event(
        public_id=event_public_id,
        workspace_id=endpoint.workspace_id,
        endpoint_id=endpoint.id,
        event_type=event_type,
        raw_body=raw_text,
        payload_json=parsed_json,
        payload_size_bytes=len(raw_bytes),
        headers=sanitized_hdrs,
        signature_valid=True,
        signature_error=None,
        processing_status="queued" if has_destination else "verified",
        delivery_status="pending" if has_destination else "skipped",
        source_ip=client_ip,
    )
    db.add(event)
    await db.flush()

    delivery_id: uuid.UUID | None = None
    if has_destination and endpoint.destination_url:
        delivery = Delivery(
            workspace_id=endpoint.workspace_id,
            event_id=event.id,
            endpoint_id=endpoint.id,
            destination_url=endpoint.destination_url,
            is_replay=False,
            status="pending",
            attempt_count=0,
            max_attempts=1 + endpoint.max_retries,
        )
        db.add(delivery)
        await db.flush()
        delivery_id = delivery.id

    await db.commit()

    if delivery_id is not None:
        await dispatch_delivery(db, delivery_id)

    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content={
            "status": "accepted",
            "id": str(event.id),
            "event_id": event.public_id,
            "event_type": event.event_type,
            "delivery_id": str(delivery_id) if delivery_id else None,
        },
    )
