"""Event listing, inspection, retention purge, and replay endpoints."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import AuthPrincipal, get_auth_principal, resolve_workspace_context
from app.core.database import get_db
from app.models.endpoint import Endpoint
from app.models.event import Delivery, Event
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.event import (
    DeliveryAttemptResponse,
    DeliveryDetailResponse,
    EventDetailResponse,
    EventResponse,
    ReplayRequest,
    ReplayResponse,
    RetryJobResponse,
)
from app.services.audit import record_audit_log
from app.services.dispatcher import dispatch_delivery

router = APIRouter(prefix="/events", tags=["events"])


async def _load_delivery_detail(db: AsyncSession, delivery_id: uuid.UUID) -> DeliveryDetailResponse:
    res = await db.execute(
        select(Delivery)
        .options(selectinload(Delivery.attempts), selectinload(Delivery.retry_jobs))
        .where(Delivery.id == delivery_id)
    )
    delivery = res.scalar_one()
    return _to_delivery_detail(delivery)


def _to_delivery_detail(delivery: Delivery) -> DeliveryDetailResponse:
    from app.schemas.event import DeliveryResponse

    base = DeliveryResponse.model_validate(delivery)
    attempts = sorted(delivery.attempts, key=lambda a: a.attempt_number)
    retry_jobs = sorted(delivery.retry_jobs, key=lambda r: r.attempt_number)
    return DeliveryDetailResponse(
        **base.model_dump(),
        attempts=[DeliveryAttemptResponse.model_validate(a) for a in attempts],
        retry_jobs=[RetryJobResponse.model_validate(r) for r in retry_jobs],
    )


@router.get(
    "",
    response_model=PaginatedResponse[EventResponse],
    summary="List and filter webhook events in a workspace",
)
async def list_events(
    workspace_id: uuid.UUID = Query(...),
    endpoint_id: uuid.UUID | None = Query(default=None),
    event_type: str | None = Query(default=None),
    delivery_status: str | None = Query(default=None),
    processing_status: str | None = Query(default=None),
    signature_valid: bool | None = Query(default=None),
    search: str | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[EventResponse]:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="viewer")

    filters = [Event.workspace_id == ctx.workspace.id]
    if endpoint_id:
        filters.append(Event.endpoint_id == endpoint_id)
    if event_type:
        filters.append(Event.event_type == event_type)
    if delivery_status:
        filters.append(Event.delivery_status == delivery_status)
    if processing_status:
        filters.append(Event.processing_status == processing_status)
    if signature_valid is not None:
        filters.append(Event.signature_valid.is_(signature_valid))
    if date_from:
        filters.append(Event.received_at >= date_from)
    if date_to:
        filters.append(Event.received_at <= date_to)
    if search:
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Event.public_id.ilike(term),
                Event.event_type.ilike(term),
                Event.raw_body.ilike(term),
            )
        )

    total = (await db.execute(select(func.count()).select_from(Event).where(*filters))).scalar_one()
    stmt = (
        select(Event)
        .where(*filters)
        .order_by(Event.received_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    events = (await db.execute(stmt)).scalars().all()
    pages = max(1, (total + page_size - 1) // page_size)
    return PaginatedResponse(
        items=[EventResponse.model_validate(e) for e in events],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.get("/{event_id}", response_model=EventDetailResponse, summary="Inspect event details")
async def get_event(
    event_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> EventDetailResponse:
    res = await db.execute(select(Event).where(Event.id == event_id))
    event = res.scalar_one_or_none()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    await resolve_workspace_context(event.workspace_id, principal, db, min_role="viewer")

    del_res = await db.execute(
        select(Delivery)
        .options(selectinload(Delivery.attempts), selectinload(Delivery.retry_jobs))
        .where(or_(Delivery.event_id == event.id, Delivery.replay_source_event_id == event.id))
        .order_by(Delivery.created_at.desc())
    )
    deliveries = [_to_delivery_detail(d) for d in del_res.scalars().all()]
    base = EventResponse.model_validate(event)
    return EventDetailResponse(
        **base.model_dump(),
        raw_body=event.raw_body,
        payload_json=event.payload_json,
        headers=event.headers,
        deliveries=deliveries,
    )


@router.post(
    "/{event_id}/replay",
    response_model=ReplayResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Replay a previously received event to its endpoint or another workspace endpoint",
)
async def replay_event(
    event_id: uuid.UUID,
    payload: ReplayRequest,
    request: Request,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> ReplayResponse:
    event = (await db.execute(select(Event).where(Event.id == event_id))).scalar_one_or_none()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    ctx = await resolve_workspace_context(event.workspace_id, principal, db, min_role="developer")

    if not event.signature_valid or event.processing_status == "malformed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot replay a rejected or malformed event",
        )

    target_endpoint_id = payload.destination_endpoint_id or event.endpoint_id
    target_ep = (
        await db.execute(
            select(Endpoint).where(
                Endpoint.id == target_endpoint_id,
                Endpoint.workspace_id == ctx.workspace.id,
                Endpoint.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if not target_ep:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Destination endpoint not found in this workspace",
        )
    if not target_ep.destination_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Destination endpoint has no configured destination_url",
        )

    replay_delivery = Delivery(
        workspace_id=ctx.workspace.id,
        event_id=event.id,
        endpoint_id=target_ep.id,
        destination_url=target_ep.destination_url,
        is_replay=True,
        replay_source_event_id=event.id,
        status="pending",
        attempt_count=0,
        max_attempts=1 + target_ep.max_retries,
    )
    db.add(replay_delivery)
    await db.flush()

    await record_audit_log(
        db,
        action="event.replayed",
        resource_type="event",
        resource_id=str(event.id),
        workspace_id=ctx.workspace.id,
        actor_user_id=principal.user_id,
        actor_type=principal.actor_type,
        ip_address=request.client.host if request.client else None,
        details={
            "delivery_id": str(replay_delivery.id),
            "target_endpoint_id": str(target_ep.id),
        },
    )
    await db.commit()

    await dispatch_delivery(db, replay_delivery.id)
    detailed = await _load_delivery_detail(db, replay_delivery.id)
    return ReplayResponse(original_event_id=event.id, delivery=detailed)


@router.get(
    "/{event_id}/replays",
    response_model=list[DeliveryDetailResponse],
    summary="List replay delivery history for an event",
)
async def list_event_replays(
    event_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> list[DeliveryDetailResponse]:
    event = (await db.execute(select(Event).where(Event.id == event_id))).scalar_one_or_none()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    await resolve_workspace_context(event.workspace_id, principal, db, min_role="viewer")

    res = await db.execute(
        select(Delivery)
        .options(selectinload(Delivery.attempts), selectinload(Delivery.retry_jobs))
        .where(Delivery.replay_source_event_id == event.id, Delivery.is_replay.is_(True))
        .order_by(Delivery.created_at.desc())
    )
    return [_to_delivery_detail(d) for d in res.scalars().all()]


@router.post(
    "/retention/purge",
    response_model=MessageResponse,
    summary="Purge events older than the workspace retention policy",
)
async def purge_expired_events(
    workspace_id: uuid.UUID = Query(...),
    request: Request = None,  # type: ignore[assignment]
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="admin")
    cutoff = datetime.now(UTC) - timedelta(days=ctx.workspace.retention_days)
    res = await db.execute(
        delete(Event).where(Event.workspace_id == ctx.workspace.id, Event.received_at < cutoff)
    )
    purged_count = res.rowcount or 0
    await record_audit_log(
        db,
        action="events.retention_purged",
        resource_type="workspace",
        resource_id=str(ctx.workspace.id),
        workspace_id=ctx.workspace.id,
        actor_user_id=principal.user_id,
        actor_type=principal.actor_type,
        ip_address=request.client.host if request and request.client else None,
        details={"purged_count": purged_count, "retention_days": ctx.workspace.retention_days},
    )
    await db.commit()
    return MessageResponse(message=f"Purged {purged_count} expired event(s)")
