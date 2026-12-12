"""ARQ background worker for webhook deliveries and retry recovery."""

import uuid
from datetime import UTC, datetime

from arq.connections import RedisSettings
from arq.cron import cron
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.event import RetryJob
from app.services.delivery_engine import execute_delivery_attempt


async def deliver_webhook_task(ctx: dict, delivery_id_str: str) -> str:
    """ARQ task executing a single webhook delivery attempt."""
    delivery_id = uuid.UUID(delivery_id_str)
    async with AsyncSessionLocal() as db:
        delivery = await execute_delivery_attempt(db, delivery_id)
        return delivery.status if delivery else "missing"


async def recover_due_retries(ctx: dict) -> int:
    """Cron sweep recovering any due RetryJobs missed during worker restarts."""
    now = datetime.now(UTC)
    recovered = 0
    async with AsyncSessionLocal() as db:
        res = await db.execute(
            select(RetryJob)
            .where(RetryJob.status == "scheduled", RetryJob.scheduled_for <= now)
            .limit(100)
        )
        jobs = res.scalars().all()
        for job in jobs:
            await execute_delivery_attempt(db, job.delivery_id)
            recovered += 1
    return recovered


class WorkerSettings:
    """ARQ WorkerSettings entrypoint (`arq app.workers.worker.WorkerSettings`)."""

    functions = [deliver_webhook_task]
    cron_jobs = [cron(recover_due_retries, second={0, 15, 30, 45})]
    redis_settings = RedisSettings.from_dsn(get_settings().REDIS_URL)
    max_jobs = 20
    job_timeout = 90
