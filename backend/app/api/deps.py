"""Authentication and workspace RBAC FastAPI dependencies."""

import hashlib 
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime 

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.user import User
from app.models.workspace import ApiKey, Workspace, WorkspaceMember
from app.security.jwt import TokenError, decode_access_token

ROLE_RANK: dict[str, int] = {
    "viewer": 10,
    "developer": 20,
    "admin": 30,
    "owner": 40,
}

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthPrincipal:
    """Authenticated caller (user via JWT or workspace-scoped API key)."""

    user: User | None
    api_key: ApiKey | None
    actor_type: str  # "user" | "api_key"

    @property
    def user_id(self) -> uuid.UUID | None:
        return self.user.id if self.user else None


async def get_auth_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
) -> AuthPrincipal:
    """Authenticate via Bearer JWT or X-API-Key header."""
    if credentials and credentials.scheme.lower() == "bearer":
        try:
            payload = decode_access_token(credentials.credentials)
            user_id = uuid.UUID(payload["sub"])
        except (TokenError, ValueError, KeyError) as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired access token",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is inactive or missing",
            )
        return AuthPrincipal(user=user, api_key=None, actor_type="user")

    if x_api_key:
        key_hash = hashlib.sha256(x_api_key.encode("utf-8")).hexdigest()
        result = await db.execute(select(ApiKey).where(ApiKey.key_hash == key_hash))
        api_key = result.scalar_one_or_none()
        now = datetime.now(UTC)
        if not api_key or api_key.revoked_at is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or revoked API key"
            )
        if api_key.expires_at is not None:
            exp = (
                api_key.expires_at
                if api_key.expires_at.tzinfo is not None
                else api_key.expires_at.replace(tzinfo=UTC)
            )
            if exp <= now:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED, detail="API key has expired"
                )
        api_key.last_used_at = now
        await db.commit()
        return AuthPrincipal(user=None, api_key=api_key, actor_type="api_key")

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication credentials were not provided",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    principal: AuthPrincipal = Depends(get_auth_principal),
) -> User:
    """Require a JWT-authenticated human user."""
    if not principal.user:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint requires user JWT authentication",
        )
    return principal.user


@dataclass
class WorkspaceContext:
    """Verified workspace and caller's effective role."""

    workspace: Workspace
    role: str
    principal: AuthPrincipal


async def resolve_workspace_context(
    workspace_id: uuid.UUID,
    principal: AuthPrincipal,
    db: AsyncSession,
    min_role: str = "viewer",
) -> WorkspaceContext:
    """Verify workspace exists, is not deleted, and caller holds at least min_role."""
    ws_result = await db.execute(
        select(Workspace).where(Workspace.id == workspace_id, Workspace.deleted_at.is_(None))
    )
    workspace = ws_result.scalar_one_or_none()
    if not workspace:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")

    if principal.api_key:
        if principal.api_key.workspace_id != workspace.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="API key does not belong to this workspace",
            )
        role = principal.api_key.role
    else:
        assert principal.user is not None
        mem_result = await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.user_id == principal.user.id,
            )
        )
        member = mem_result.scalar_one_or_none()
        if not member:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this workspace",
            )
        role = member.role

    if ROLE_RANK.get(role, 0) < ROLE_RANK.get(min_role, 0):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Insufficient permissions: requires at least '{min_role}' role",
        )

    return WorkspaceContext(workspace=workspace, role=role, principal=principal)
