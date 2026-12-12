# HookForge REST API Reference

Base URL: `/api/v1` (interactive OpenAPI docs served at `/docs` and `/redoc`).

## Health
- `GET /health/live` — Liveness probe
- `GET /health/ready` — Readiness probe

## Authentication (`/api/v1/auth`)
- `POST /auth/register` — Register user, create default workspace, return JWT + refresh token
- `POST /auth/login` — Authenticate with email & password
- `POST /auth/refresh` — Rotate refresh token (with reuse detection across token family)
- `POST /auth/logout` — Revoke refresh token family
- `GET /auth/me` — Get current user profile
- `PATCH /auth/me` — Update current user profile
- `POST /auth/password-reset/request` — Request password reset token (`debug_reset_token` exposed only in `development`/`test`)
- `POST /auth/password-reset/confirm` — Complete password reset

## Workspaces, RBAC & API Keys (`/api/v1/workspaces`)
- `GET /workspaces` — List workspaces for current user or API key
- `POST /workspaces` — Create workspace
- `GET /workspaces/{workspace_id}` — Get workspace (`viewer+`)
- `PATCH /workspaces/{workspace_id}` — Update name / `retention_days` (`admin+`)
- `DELETE /workspaces/{workspace_id}` — Soft-delete workspace (`owner`)
- `GET /workspaces/{workspace_id}/members` — List members (`viewer+`)
- `POST /workspaces/{workspace_id}/members` — Add member (`admin+`)
- `PATCH /workspaces/{workspace_id}/members/{user_id}` — Update role (`admin+`)
- `DELETE /workspaces/{workspace_id}/members/{user_id}` — Remove member (`admin+`)
- `GET /workspaces/{workspace_id}/api-keys` — List API keys (`developer+`)
- `POST /workspaces/{workspace_id}/api-keys` — Issue API key, returns `plaintext_key` once (`admin+`)
- `DELETE /workspaces/{workspace_id}/api-keys/{key_id}` — Revoke API key (`admin+`)
- `GET /workspaces/{workspace_id}/audit-logs` — List audit logs (`admin+`)

## Endpoints (`/api/v1/endpoints`)
- `GET /endpoints?workspace_id=...` — Paginated endpoint list (`viewer+`)
- `POST /endpoints` — Create endpoint, returns `signing_secret` once (`developer+`)
- `GET /endpoints/{endpoint_id}` — Get endpoint metadata & `secret_hint` (`viewer+`)
- `PATCH /endpoints/{endpoint_id}` — Update destination URL, active flag, timestamp protection, retry policy (`developer+`)
- `POST /endpoints/{endpoint_id}/rotate-secret` — Rotate secret, returns new `signing_secret` once (`developer+`)
- `DELETE /endpoints/{endpoint_id}` — Soft-delete endpoint (`admin+`)
- `POST /endpoints/{endpoint_id}/signed-curl` — Generate signed payload & cURL command (`developer+`)

## Ingestion (`/api/v1/ingest`)
- `POST /ingest/{endpoint_id}` — Verify `X-HookForge-Signature` (`sha256=<hex>`) over exact raw bytes, validate optional `X-HookForge-Timestamp`, persist event, and enqueue delivery.

## Events & Replay (`/api/v1/events`)
- `GET /events?workspace_id=...` — Filterable paginated event list (`viewer+`)
- `GET /events/{event_id}` — Event detail with raw payload, parsed JSON, sanitized headers, and deliveries (`viewer+`)
- `POST /events/{event_id}/replay` — Replay verified event to original or another workspace endpoint (`developer+`)
- `GET /events/{event_id}/replays` — List replay deliveries for event (`viewer+`)
- `POST /events/retention/purge?workspace_id=...` — Purge events older than `retention_days` (`admin+`)

## Deliveries (`/api/v1/deliveries`)
- `GET /deliveries?workspace_id=...` — List deliveries (`viewer+`)
- `GET /deliveries/{delivery_id}` — Delivery detail with attempts and retry jobs (`viewer+`)
- `POST /deliveries/{delivery_id}/retry` — Trigger manual retry (`developer+`)

## Analytics (`/api/v1/analytics`)
- `GET /analytics/overview?workspace_id=...&days=7` — Database-computed KPIs, time series, status distribution, active endpoints, and recent errors (`viewer+`)
