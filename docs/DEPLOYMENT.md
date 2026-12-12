# HookForge Deployment Guide

## 1. Docker Compose (Recommended for Self-Hosting)

1. Generate production keys:

```bash
python -c "import secrets; print('JWT_SECRET_KEY=' + secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print('SECRET_ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```

2. Create `.env` from `.env.example`, set `ENVIRONMENT=production`, set strong `POSTGRES_PASSWORD`, `JWT_SECRET_KEY`, `SECRET_ENCRYPTION_KEY`, and `CORS_ORIGINS` / `PUBLIC_BASE_URL` to your domain.

3. Launch the stack:

```bash
docker compose up -d --build
```

Services started:
- `postgres` (PostgreSQL 16 with persistent volume `postgres_data`)
- `redis` (Redis 7 with AOF persistence `redis_data`)
- `backend` (runs `alembic upgrade head` then `uvicorn app.main:app`)
- `worker` (`arq app.workers.worker.WorkerSettings`)
- `frontend` (compiled Vue 3 SPA served by Nginx)
- `nginx` (reverse proxy exposing port `8080`)

## 2. Database Migrations

To create or apply migrations manually:

```bash
cd backend
alembic upgrade head
```

## 3. Health Checks

- Liveness: `GET /health/live`
- Readiness: `GET /health/ready`
