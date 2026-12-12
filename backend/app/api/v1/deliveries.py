"""Delivery inspection and manual retry endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import AuthPrincipal, get_auth_principal, resolve_workspace_context
from app.core.database import get_db
from app.models.event import Delivery
from app.schemas.common import PaginatedResponse
from app.schemas.event import (
    DeliveryAttemptResponse,
    DeliveryDetailResponse,
    DeliveryResponse,
    RetryJobResponse,
)
from app.services.audit import record_audit_log
from app.services.dispatcher import dispatch_delivery

router = APIRouter(prefix="/deliveries", tags=["deliveries"])


@router.get(
    "",
    response_model=PaginatedResponse[DeliveryResponse],
    summary="List deliveries in a workspace",
)
async def list_deliveries(
    workspace_id: uuid.UUID = Query(...),
    status_filter: str | None = Query(default=None, alias="status"),
    endpoint_id: uuid.UUID | None = Query(default=None),
    is_replay: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[DeliveryResponse]:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="viewer")
    filters = [Delivery.workspace_id == ctx.workspace.id]
    if status_filter:
        filters.append(Delivery.status == status_filter)
    if endpoint_id:
        filters.append(Delivery.endpoint_id == endpoint_id)
    if is_replay is not None:
        filters.append(Delivery.is_replay.is_(is_replay))

    total = (
        await db.execute(select(func.count()).select_from(Delivery).where(*filters))
    ).scalar_one()
    rows = (
        await db.execute(
            select(Delivery)
            .where(*filters)
            .order_by(Delivery.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    pages = max(1, (total + page_size - 1) // page_size)
    return PaginatedResponse(
        items=[DeliveryResponse.model_validate(d) for d in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.get(
    "/{delivery_id}",
    response_model=DeliveryDetailResponse,
    summary="Get delivery details, attempt history, and scheduled retry jobs",
)
async def get_delivery(
    delivery_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> DeliveryDetailResponse:
    res = await db.execute(
        select(Delivery)
        .options(selectinload(Delivery.attempts), selectinload(Delivery.retry_jobs))
        .where(Delivery.id == delivery_id)
    )
    delivery = res.scalar_one_or_none()
    if not delivery:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery not found")

    await resolve_workspace_context(delivery.workspace_id, principal, db, min_role="viewer")
    base = DeliveryResponse.model_validate(delivery)
    return DeliveryDetailResponse(
        **base.model_dump(),
        attempts=[
            DeliveryAttemptResponse.model_validate(a)
            for a in sorted(delivery.attempts, key=lambda x: x.attempt_number)
        ],
        retry_jobs=[
            RetryJobResponse.model_validate(r)
            for r in sorted(delivery.retry_jobs, key=lambda x: x.attempt_number)
        ],
    )


@router.post(
    "/{delivery_id}/retry",
    response_model=DeliveryDetailResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Manually retry a failed or dead-letter delivery",
)
async def manual_retry_delivery(
    delivery_id: uuid.UUID,
    request: Request,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> DeliveryDetailResponse:
    delivery = (
        await db.execute(select(Delivery).where(Delivery.id == delivery_id))
    ).scalar_one_or_none()
    if not delivery:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery not found")

    ctx = await resolve_workspace_context(
        delivery.workspace_id, principal, db, min_role="developer"
    )
    if delivery.status == "succeeded":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Delivery has already succeeded",
        )

    if delivery.attempt_count >= delivery.max_attempts:
        delivery.max_attempts = delivery.attempt_count + 1
    delivery.status = "pending"
    delivery.next_retry_at = None
    delivery.completed_at = None

    await record_audit_log(
        db,
        action="delivery.manual_retry",
        resource_type="delivery",
        resource_id=str(delivery.id),
        workspace_id=ctx.workspace.id,
        actor_user_id=principal.user_id,
        actor_type=principal.actor_type,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()

    await dispatch_delivery(db, delivery.id, delay_seconds=0)

    res = await db.execute(
        select(Delivery)
        .options(selectinload(Delivery.attempts), selectinload(Delivery.retry_jobs))
        .where(Delivery.id == delivery.id)
    )
    refreshed = res.scalar_one()
    base = DeliveryResponse.model_validate(refreshed)
    return DeliveryDetailResponse(
        **base.model_dump(),
        attempts=[
            DeliveryAttemptResponse.model_validate(a)
            for a in sorted(refreshed.attempts, key=lambda x: x.attempt_number)
        ],
        retry_jobs=[
            RetryJobResponse.model_validate(r)
            for r in sorted(refreshed.retry_jobs, key=lambda x: x.attempt_number)
        ],
    )
