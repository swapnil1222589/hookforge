# Changelog

All notable changes to HookForge will be documented in this file.

## [0.1.0] - 2026-12-12
 
### Added
- FastAPI backend with versioned `/api/v1` REST API and OpenAPI documentation.
- PostgreSQL / SQLAlchemy 2 async relational schema and Alembic migrations (`0001_initial`).
- Argon2id authentication, JWT access tokens, refresh token rotation with reuse detection, password reset flow, and workspace RBAC (`owner`, `admin`, `developer`, `viewer`).
- Scoped workspace API keys (`X-API-Key`) and immutable security audit logging.
- Webhook endpoint CRUD with envelope-encrypted signing secrets (AES-256-GCM DEK wrapped by master Fernet key) and secret rotation.
- Raw-byte HMAC-SHA256 ingestion engine (`POST /api/v1/ingest/{endpoint_id}`) with optional timestamp replay protection and header redaction. 
- Asynchronous HTTP delivery engine with SSRF protection (private/loopback/metadata IP blocking, DNS-rebinding pinning, disabled redirects), configurable exponential backoff with jitter, dead-letter states, manual retry, and ARQ/Redis worker recovery cron.
- Event replay endpoint (`POST /api/v1/events/{event_id}/replay`) and replay history comparison.
- Analytics overview API computed from database records.
- Vue 3 + TypeScript + Tailwind CSS v4 + Pinia + ECharts dashboard with cURL generator and live test webhook tool. 
- Docker Compose deployment stack (PostgreSQL, Redis, FastAPI, ARQ worker, Vue/Nginx, reverse proxy) and GitHub Actions CI pipeline.
