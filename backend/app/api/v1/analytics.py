"""Real-time analytics computed directly from PostgreSQL/SQLite records."""

import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthPrincipal, get_auth_principal, resolve_workspace_context
from app.core.database import get_db
from app.models.endpoint import Endpoint
from app.models.event import Delivery, DeliveryAttempt, Event
from app.schemas.event import (
    AnalyticsOverviewResponse,
    EndpointActivityItem,
    RecentErrorItem,
    StatusCount,
    TimeSeriesPoint,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get(
    "/overview",
    response_model=AnalyticsOverviewResponse,
    summary="Compute workspace webhook and delivery analytics from stored records",
)
async def analytics_overview(
    workspace_id: uuid.UUID = Query(...),
    days: int = Query(default=7, ge=1, le=90),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsOverviewResponse:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="viewer")
    now = datetime.now(UTC)
    start_dt = date_from or (now - timedelta(days=days))
    end_dt = date_to or now

    events = (
        await db.execute(
            select(Event).where(
                Event.workspace_id == ctx.workspace.id,
                Event.received_at >= start_dt,
                Event.received_at <= end_dt,
            )
        )
    ).scalars().all()

    deliveries = (
        await db.execute(
            select(Delivery).where(
                Delivery.workspace_id == ctx.workspace.id,
                Delivery.created_at >= start_dt,
                Delivery.created_at <= end_dt,
            )
        )
    ).scalars().all()

    delivery_ids = [d.id for d in deliveries]
    attempts: list[DeliveryAttempt] = []
    if delivery_ids:
        attempts = (
            await db.execute(
                select(DeliveryAttempt).where(DeliveryAttempt.delivery_id.in_(delivery_ids))
            )
        ).scalars().all()

    endpoints = (
        await db.execute(
            select(Endpoint).where(
                Endpoint.workspace_id == ctx.workspace.id,
                Endpoint.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    endpoint_map = {e.id: e for e in endpoints}

    total_events = len(events)
    successful_deliveries = sum(1 for d in deliveries if d.status == "succeeded")
    failed_deliveries = sum(1 for d in deliveries if d.status in {"failed", "dead_letter"})
    pending_retries = sum(1 for d in deliveries if d.status in {"retrying", "pending"})
    completed_count = successful_deliveries + failed_deliveries
    success_rate = (
        round((successful_deliveries / completed_count) * 100, 2) if completed_count else 0.0
    )
    failure_rate = (
        round((failed_deliveries / completed_count) * 100, 2) if completed_count else 0.0
    )

    avg_response_ms = (
        round(sum(a.duration_ms for a in attempts) / len(attempts), 2) if attempts else 0.0
    )
    retried_deliveries = sum(1 for d in deliveries if d.attempt_count > 1)
    retry_frequency = round((retried_deliveries / len(deliveries)) * 100, 2) if deliveries else 0.0

    # Time series grouped by day (YYYY-MM-DD)
    buckets: dict[str, dict[str, int]] = defaultdict(
        lambda: {"events": 0, "succeeded": 0, "failed": 0}
    )
    for ev in events:
        key = ev.received_at.strftime("%Y-%m-%d")
        buckets[key]["events"] += 1
    for d in deliveries:
        key = d.created_at.strftime("%Y-%m-%d")
        if d.status == "succeeded":
            buckets[key]["succeeded"] += 1
        elif d.status in {"failed", "dead_letter"}:
            buckets[key]["failed"] += 1

    events_over_time = [
        TimeSeriesPoint(bucket=k, **buckets[k]) for k in sorted(buckets.keys())
    ]

    # HTTP status distribution across attempts
    dist_counts: dict[str, int] = defaultdict(int)
    for att in attempts:
        if att.response_status is None:
            dist_counts["network_error"] += 1
        elif 200 <= att.response_status < 300:
            dist_counts["2xx"] += 1
        elif 300 <= att.response_status < 400:
            dist_counts["3xx"] += 1
        elif 400 <= att.response_status < 500:
            dist_counts["4xx"] += 1
        else:
            dist_counts["5xx"] += 1

    response_distribution = [
        StatusCount(status_group=k, count=v) for k, v in sorted(dist_counts.items())
    ]

    # Most active endpoints
    ep_event_counts: dict[uuid.UUID, int] = defaultdict(int)
    ep_del_ok: dict[uuid.UUID, int] = defaultdict(int)
    ep_del_total: dict[uuid.UUID, int] = defaultdict(int)
    for ev in events:
        ep_event_counts[ev.endpoint_id] += 1
    for d in deliveries:
        if d.status in {"succeeded", "failed", "dead_letter"}:
            ep_del_total[d.endpoint_id] += 1
            if d.status == "succeeded":
                ep_del_ok[d.endpoint_id] += 1

    active_endpoints: list[EndpointActivityItem] = []
    sorted_ep_counts = sorted(
        ep_event_counts.items(), key=lambda item: item[1], reverse=True
    )[:10]
    for ep_id, count in sorted_ep_counts:
        ep = endpoint_map.get(ep_id)
        if not ep:
            continue
        tot = ep_del_total[ep_id]
        rate = round((ep_del_ok[ep_id] / tot) * 100, 2) if tot else 100.0
        active_endpoints.append(
            EndpointActivityItem(
                endpoint_id=ep.id,
                endpoint_name=ep.name,
                public_id=ep.public_id,
                event_count=count,
                success_rate=rate,
            )
        )

    # Recent delivery errors
    failed_list = sorted(
        [d for d in deliveries if d.last_error],
        key=lambda d: d.updated_at,
        reverse=True,
    )[:10]
    recent_errors = [
        RecentErrorItem(
            delivery_id=d.id,
            event_id=d.event_id,
            endpoint_id=d.endpoint_id,
            http_status=d.last_http_status,
            error=d.last_error or "Unknown delivery error",
            occurred_at=d.updated_at,
        )
        for d in failed_list
    ]

    return AnalyticsOverviewResponse(
        total_events=total_events,
        successful_deliveries=successful_deliveries,
        failed_deliveries=failed_deliveries,
        pending_retries=pending_retries,
        delivery_success_rate=success_rate,
        failure_rate=failure_rate,
        avg_response_time_ms=avg_response_ms,
        retry_frequency=retry_frequency,
        events_over_time=events_over_time,
        response_distribution=response_distribution,
        active_endpoints=active_endpoints,
        recent_errors=recent_errors,
    )
