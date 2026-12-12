# HookForge

**Receive. Inspect. Verify. Retry. Replay.**

HookForge is an open-source webhook reliability and developer infrastructure platform built with Python 3.12+, FastAPI, PostgreSQL, Redis/ARQ, and Vue 3 + TypeScript.

---

## Key Features

- **Webhook Endpoint Management**: Generate unique ingestion URLs (`ep_*`), envelope-encrypted signing secrets (`whsec_*`, shown once), secret rotation, per-endpoint retry schedules, and enable/disable controls.
- **Raw-Byte HMAC-SHA256 Ingestion**: Verifies `X-HookForge-Signature: sha256=<hex_digest>` in constant time over exact raw request bytes without JSON reserialization, with optional `X-HookForge-Timestamp` replay-protection windows.
- **Event Inspection & Retention**: Persist raw payloads, parsed JSON, and sanitized headers (with sensitive auth headers redacted). Filter by endpoint, status, signature validity, date range, or payload text.
- **SSRF-Protected Asynchronous Delivery Engine**: Dispatches HTTP POST deliveries via ARQ + Redis workers with IP/DNS validation, DNS-rebinding connection pinning, disabled HTTP redirects, response size limits, and duration tracking.
- **Configurable Automatic & Manual Retries**: Exponential backoff with jitter (default: `0s, 5s, 30s, 2m, 10m`), retryable status-code filtering, idempotent `RetryJob` records, worker recovery cron sweep, and dead-letter handling.
- **Event Replay Console**: Replay any verified event to its original endpoint or another workspace endpoint with full audit logging and attempt comparison.
- **Developer Tools**: Ready-to-use signed cURL generator and live test webhook runner.
- **Workspace RBAC & API Keys**: Multi-workspace isolation with `owner`, `admin`, `developer`, and `viewer` roles, JWT refresh-token rotation + reuse detection, Argon2id password hashing, and scoped `X-API-Key` credentials.
- **Analytics Dashboard**: Database-backed success/failure rates, latency, retry frequency, HTTP response distributions, and time-series charts via Apache ECharts.

---

## Architecture

```mermaid
flowchart LR
    Producer["Webhook Producer"] -->|"POST /api/v1/ingest/{endpoint_id}"| Nginx["Nginx Reverse Proxy"]
    Browser["Developer Browser (Vue 3 SPA)"] -->|"REST API + JWT"| Nginx
    Nginx -->|"HTTP :8000"| API["FastAPI Backend"]
    API -->|"SQLAlchemy 2 Async"| PG[("PostgreSQL 16")]
    API -->|"Enqueue Jobs"| Redis[("Redis 7")]
    Worker["ARQ Async Worker"] -->|"Pop Jobs + Recovery Cron"| Redis
    Worker -->|"Read/Write Attempts"| PG
    Worker -->|"SSRF-Pinned POST"| Dest["Destination Webhook URL"]
```

---

## Technology Stack

- **Backend**: Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic, PostgreSQL (`asyncpg`), Redis + ARQ, PyJWT, `argon2-cffi`, `cryptography`, HTTPX
- **Frontend**: Vue 3, TypeScript, Vite, Tailwind CSS v4, Pinia, Vue Router, Axios, Apache ECharts (`vue-echarts`), Lucide Icons
- **Infrastructure & QA**: Docker, Docker Compose, Nginx, GitHub Actions, Pytest, Ruff, Vitest, Playwright

---

## Quick Start with Docker Compose

1. Copy the example environment file and replace placeholder secrets:

```bash
cp .env.example .env
```

2. Build and start all services (`postgres`, `redis`, `backend`, `worker`, `frontend`, `nginx`):

```bash
docker compose up --build
```

3. Access HookForge:
   - **Dashboard**: `http://localhost:8080`
   - **OpenAPI / Swagger Docs**: `http://localhost:8080/docs`
   - **Health Checks**: `http://localhost:8080/health/live` and `http://localhost:8080/health/ready`

---

## Local Development Setup (Without Docker)

### Backend

```bash
cd backend
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

To run the background ARQ worker (requires Redis):

```bash
cd backend
arq app.workers.worker.WorkerSettings
```

> For local development without Redis, set `WORKER_INLINE_FALLBACK=true` in `.env` so deliveries execute inline during ingestion/replay.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Vite serves the frontend on `http://localhost:5173` and proxies `/api` and `/health` to `http://127.0.0.1:8000`.

---

## Environment Variables

See [`.env.example`](.env.example) for the complete list:

| Variable | Description | Default |
|---|---|---|
| `JWT_SECRET_KEY` | Secret used to sign JWT access tokens | Dev placeholder (must change) |
| `SECRET_ENCRYPTION_KEY` | 32-byte URL-safe base64 Fernet key wrapping per-secret AES-256-GCM DEKs | Dev placeholder (must change) |
| `DATABASE_URL` | Async SQLAlchemy connection string | `sqlite+aiosqlite:///./hookforge.db` (dev) / PostgreSQL in Compose |
| `REDIS_URL` | Redis DSN for ARQ worker queue | `redis://redis:6379/0` |
| `WORKER_INLINE_FALLBACK` | Execute deliveries inline when Redis is unavailable | `false` |
| `MAX_INGEST_PAYLOAD_BYTES` | Maximum incoming webhook body size | `1048576` (1 MiB) |
| `ALLOW_PRIVATE_DELIVERY_URLS` | Allow loopback/private destinations (keep `false` in production) | `false` |

---

## Example Webhook Integration

```python
import hashlib
import hmac
import time
import requests

secret = "whsec_..."
raw_body = b'{"event":"payment.success","amount":4900}'
timestamp = str(int(time.time()))
signed_payload = f"{timestamp}.".encode("utf-8") + raw_body
signature = "sha256=" + hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()

resp = requests.post(
    "http://localhost:8080/api/v1/ingest/ep_your_endpoint_id",
    data=raw_body,
    headers={
        "Content-Type": "application/json",
        "X-HookForge-Timestamp": timestamp,
        "X-HookForge-Signature": signature,
    },
    timeout=10,
)
print(resp.status_code, resp.json())
```

---

## Running Tests

### Backend

```bash
cd backend
ruff check app tests
pytest -v
```

### Frontend

```bash
cd frontend
npm run typecheck
npm test
npm run build
```

### End-to-End (Playwright)

With backend and frontend running locally:

```bash
cd frontend
npx playwright install chromium
npm run test:e2e
```

---

## Screenshots

> Add screenshots of the Overview, Endpoints/cURL modal, Event Inspector, Replay Console, and Analytics dashboard in `docs/images/` before tagging a public release.

---

## Security & Documentation

- [Architecture Overview](docs/ARCHITECTURE.md)
- [REST API Reference](docs/API.md)
- [Security Architecture & Threat Model](docs/SECURITY.md)
- [Deployment Guide](docs/DEPLOYMENT.md)
- [Contributing Guide](CONTRIBUTING.md)
- [Roadmap](ROADMAP.md)
- [Changelog](CHANGELOG.md)

## License

MIT License — see [LICENSE](LICENSE).
