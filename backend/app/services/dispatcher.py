"""Delivery job dispatcher (ARQ/Redis with deterministic inline fallback)."""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.event import Delivery, RetryJob

logger = logging.getLogger(__name__)


async def create_retry_job_record(
    db: AsyncSession,
    delivery: Delivery,
    attempt_number: int,
    delay_seconds: int,
) -> RetryJob | None:
    """Create an idempotent RetryJob record if not already scheduled."""
    idempotency_key = f"{delivery.id}:{attempt_number}"
    existing = await db.execute(
        select(RetryJob).where(RetryJob.idempotency_key == idempotency_key)
    )
    if existing.scalar_one_or_none():
        return None

    scheduled_for = datetime.now(UTC) + timedelta(seconds=delay_seconds)
    job = RetryJob(
        delivery_id=delivery.id,
        workspace_id=delivery.workspace_id,
        idempotency_key=idempotency_key,
        attempt_number=attempt_number,
        status="scheduled",
        scheduled_for=scheduled_for,
    )
    db.add(job)
    await db.commit()
    return job


async def dispatch_delivery(
    db: AsyncSession,
    delivery_id: uuid.UUID,
    delay_seconds: int = 0,
) -> None:
    """Enqueue a delivery attempt to ARQ/Redis, or execute inline when configured."""
    settings = get_settings()

    if settings.WORKER_INLINE_FALLBACK or settings.ENVIRONMENT == "test":
        if delay_seconds == 0:
            from app.services.delivery_engine import execute_delivery_attempt

            await execute_delivery_attempt(db, delivery_id)
        return

    try:
        from arq.connections import RedisSettings, create_pool

        pool = await create_pool(RedisSettings.from_dsn(settings.REDIS_URL))
        try:
            if delay_seconds > 0:
                await pool.enqueue_job(
                    "deliver_webhook_task",
                    str(delivery_id),
                    _defer_by=timedelta(seconds=delay_seconds),
                )
            else:
                await pool.enqueue_job("deliver_webhook_task", str(delivery_id))
        finally:
            await pool.aclose()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis/ARQ unavailable (%s); falling back to inline delivery", exc)
        if delay_seconds == 0:
            from app.services.delivery_engine import execute_delivery_attempt

            await execute_delivery_attempt(db, delivery_id)
