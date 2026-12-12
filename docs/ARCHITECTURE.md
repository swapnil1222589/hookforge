# HookForge Architecture

## Monorepo Layout

- `backend/`: FastAPI application, SQLAlchemy 2 async models, Alembic migrations, ARQ Redis worker, security primitives, and Pytest suite.
- `frontend/`: Vue 3 + TypeScript + Vite + Tailwind CSS v4 SPA, Pinia stores, Apache ECharts visualizations, Vitest unit/component tests, and Playwright E2E specs.
- `infrastructure/`: Nginx reverse proxy configuration and container startup scripts.
- `.github/`: CI workflows, issue templates, and PR template.

## Data Flow

1. **Ingestion (`POST /api/v1/ingest/{endpoint_id}`)**:
   - Validates endpoint existence and `is_active` status.
   - Enforces `MAX_INGEST_PAYLOAD_BYTES` before and after reading request bytes.
   - Decrypts the endpoint's active signing secret in memory via envelope decryption (`wrapped_dek` -> `AESGCM`).
   - Verifies `X-HookForge-Signature` (and optional `X-HookForge-Timestamp`) in constant time over exact raw request bytes.
   - Redacts sensitive headers and persists an `Event` row.
   - If `destination_url` is configured, creates a `Delivery` row and enqueues `deliver_webhook_task` on Redis/ARQ (or inline fallback in test/dev mode).
2. **Delivery & Retries (`app/services/delivery_engine.py`, `app/workers/worker.py`)**:
   - Resolves destination hostname and checks every IP against private/loopback/link-local/reserved/metadata CIDRs.
   - Pins the HTTPX connection to the resolved IP with explicit `Host` and TLS `sni_hostname` (`_PinnedSSRFTransport`), with HTTP redirects disabled (`follow_redirects=False`).
   - Records a `DeliveryAttempt` with status code, truncated response body, and duration.
   - On retryable failures (`status_code is None` or in `endpoint.retryable_status_codes`), schedules an idempotent `RetryJob` (`{delivery_id}:{attempt_number}`) with exponential backoff + jitter and enqueues a deferred ARQ job.
   - Exhausting `max_attempts` transitions the delivery to `dead_letter`.
   - `recover_due_retries` cron sweeps missed `RetryJob`s every 15 seconds if a worker crashes.
3. **Replay (`POST /api/v1/events/{event_id}/replay`)**:
   - Validates workspace RBAC (`developer+`) and target endpoint isolation.
   - Creates a new `Delivery` linked via `replay_source_event_id` and records an `AuditLog`.

## Relational Database Tables

`users`, `refresh_tokens`, `workspaces`, `workspace_members`, `api_keys`, `endpoints`, `endpoint_secrets`, `events`, `deliveries`, `delivery_attempts`, `retry_jobs`, `audit_logs`.
