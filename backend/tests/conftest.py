"""Shared pytest fixtures with isolated per-test async SQLite database."""

import os
from collections.abc import AsyncGenerator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Ensure test environment settings before importing app modules
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("WORKER_INLINE_FALLBACK", "true")

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import create_app


@pytest_asyncio.fixture
async def db_session(tmp_path) -> AsyncGenerator[AsyncSession, None]:
    """Create a fresh isolated SQLite database for each test."""
    db_file = tmp_path / "test_hookforge.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )
    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Return an HTTPX AsyncClient wired to the FastAPI app with isolated DB."""
    get_settings.cache_clear()
    app = create_app()

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        yield ac


async def register_and_get_context(
    client: AsyncClient,
    email: str = "alice@example.com",
    full_name: str = "Alice Engineer",
    password: str = "StrongPass123!",
) -> dict:
    """Register a user and return tokens, headers, and default workspace id."""
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": full_name, "password": password},
    )
    assert resp.status_code == 201, resp.text
    tokens = resp.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    ws_resp = await client.get("/api/v1/workspaces", headers=headers)
    assert ws_resp.status_code == 200
    workspace = ws_resp.json()[0]
    return {
        "tokens": tokens,
        "headers": headers,
        "user": tokens["user"],
        "workspace": workspace,
    }
