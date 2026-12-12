"""Workspace management, RBAC membership, API keys, and audit logs."""

import re
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AuthPrincipal,
    get_auth_principal,
    get_current_user,
    resolve_workspace_context,
)
from app.core.database import get_db
from app.models.event import AuditLog
from app.models.user import User
from app.models.workspace import ApiKey, Workspace, WorkspaceMember
from app.schemas.common import MessageResponse
from app.schemas.workspace import (
    ApiKeyCreate,
    ApiKeyCreateResponse,
    ApiKeyResponse,
    AuditLogResponse,
    MemberAddRequest,
    MemberResponse,
    MemberUpdateRequest,
    WorkspaceCreate,
    WorkspaceResponse,
    WorkspaceUpdate,
)
from app.security.crypto import generate_api_key
from app.services.audit import record_audit_log

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "workspace"


@router.get("", response_model=list[WorkspaceResponse], summary="List accessible workspaces")
async def list_workspaces(
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> list[WorkspaceResponse]:
    if principal.api_key:
        res = await db.execute(
            select(Workspace).where(
                Workspace.id == principal.api_key.workspace_id,
                Workspace.deleted_at.is_(None),
            )
        )
        ws = res.scalar_one_or_none()
        if not ws:
            return []
        item = WorkspaceResponse.model_validate(ws)
        item.role = principal.api_key.role  # type: ignore[assignment]
        return [item]

    assert principal.user is not None
    stmt = (
        select(Workspace, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == principal.user.id, Workspace.deleted_at.is_(None))
        .order_by(Workspace.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    results: list[WorkspaceResponse] = []
    for ws, role in rows:
        item = WorkspaceResponse.model_validate(ws)
        item.role = role  # type: ignore[assignment]
        results.append(item)
    return results


@router.post(
    "",
    response_model=WorkspaceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new workspace",
)
async def create_workspace(
    payload: WorkspaceCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    slug = payload.slug or f"{_slugify(payload.name)}-{str(uuid.uuid4())[:6]}"
    existing = await db.execute(select(Workspace).where(Workspace.slug == slug))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A workspace with this slug already exists",
        )

    ws = Workspace(
        name=payload.name.strip(),
        slug=slug,
        owner_id=current_user.id,
        retention_days=payload.retention_days,
    )
    db.add(ws)
    await db.flush()

    db.add(WorkspaceMember(workspace_id=ws.id, user_id=current_user.id, role="owner"))
    await record_audit_log(
        db,
        action="workspace.created",
        resource_type="workspace",
        resource_id=str(ws.id),
        workspace_id=ws.id,
        actor_user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        details={"name": ws.name, "slug": ws.slug},
    )
    await db.commit()
    await db.refresh(ws)

    resp = WorkspaceResponse.model_validate(ws)
    resp.role = "owner"
    return resp


@router.get("/{workspace_id}", response_model=WorkspaceResponse, summary="Get workspace details")
async def get_workspace(
    workspace_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="viewer")
    resp = WorkspaceResponse.model_validate(ctx.workspace)
    resp.role = ctx.role  # type: ignore[assignment]
    return resp


@router.patch("/{workspace_id}", response_model=WorkspaceResponse, summary="Update workspace")
async def update_workspace(
    workspace_id: uuid.UUID,
    payload: WorkspaceUpdate,
    request: Request,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="admin")
    if payload.name is not None:
        ctx.workspace.name = payload.name.strip()
    if payload.retention_days is not None:
        ctx.workspace.retention_days = payload.retention_days

    await record_audit_log(
        db,
        action="workspace.updated",
        resource_type="workspace",
        resource_id=str(ctx.workspace.id),
        workspace_id=ctx.workspace.id,
        actor_user_id=principal.user_id,
        actor_type=principal.actor_type,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(ctx.workspace)
    resp = WorkspaceResponse.model_validate(ctx.workspace)
    resp.role = ctx.role  # type: ignore[assignment]
    return resp


@router.delete("/{workspace_id}", response_model=MessageResponse, summary="Soft-delete workspace")
async def delete_workspace(
    workspace_id: uuid.UUID,
    request: Request,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="owner")
    ctx.workspace.deleted_at = datetime.now(UTC)
    await record_audit_log(
        db,
        action="workspace.deleted",
        resource_type="workspace",
        resource_id=str(ctx.workspace.id),
        workspace_id=ctx.workspace.id,
        actor_user_id=principal.user_id,
        actor_type=principal.actor_type,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    return MessageResponse(message="Workspace deleted")


@router.get(
    "/{workspace_id}/members",
    response_model=list[MemberResponse],
    summary="List workspace members",
)
async def list_members(
    workspace_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> list[MemberResponse]:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="viewer")
    stmt = (
        select(WorkspaceMember, User)
        .join(User, User.id == WorkspaceMember.user_id)
        .where(WorkspaceMember.workspace_id == ctx.workspace.id)
        .order_by(WorkspaceMember.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        MemberResponse(
            id=member.id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=member.role,  # type: ignore[arg-type]
            created_at=member.created_at,
        )
        for member, user in rows
    ]


@router.post(
    "/{workspace_id}/members",
    response_model=MemberResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add an existing user to workspace",
)
async def add_member(
    workspace_id: uuid.UUID,
    payload: MemberAddRequest,
    request: Request,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> MemberResponse:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="admin")
    email_norm = payload.email.strip().lower()
    user_res = await db.execute(select(User).where(User.email == email_norm))
    target_user = user_res.scalar_one_or_none()
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No registered user found with that email",
        )

    existing = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == ctx.workspace.id,
            WorkspaceMember.user_id == target_user.id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this workspace",
        )

    member = WorkspaceMember(
        workspace_id=ctx.workspace.id,
        user_id=target_user.id,
        role=payload.role,
    )
    db.add(member)
    await record_audit_log(
        db,
        action="member.added",
        resource_type="workspace_member",
        resource_id=str(target_user.id),
        workspace_id=ctx.workspace.id,
        actor_user_id=principal.user_id,
        actor_type=principal.actor_type,
        ip_address=request.client.host if request.client else None,
        details={"email": target_user.email, "role": payload.role},
    )
    await db.commit()
    await db.refresh(member)

    return MemberResponse(
        id=member.id,
        user_id=target_user.id,
        email=target_user.email,
        full_name=target_user.full_name,
        role=member.role,  # type: ignore[arg-type]
        created_at=member.created_at,
    )


@router.patch(
    "/{workspace_id}/members/{member_user_id}",
    response_model=MemberResponse,
    summary="Update a workspace member's role",
)
async def update_member_role(
    workspace_id: uuid.UUID,
    member_user_id: uuid.UUID,
    payload: MemberUpdateRequest,
    request: Request,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> MemberResponse:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="admin")
    stmt = (
        select(WorkspaceMember, User)
        .join(User, User.id == WorkspaceMember.user_id)
        .where(
            WorkspaceMember.workspace_id == ctx.workspace.id,
            WorkspaceMember.user_id == member_user_id,
        )
    )
    row = (await db.execute(stmt)).first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    member, user = row
    if member.role == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workspace owner role cannot be modified",
        )

    member.role = payload.role
    await record_audit_log(
        db,
        action="member.role_updated",
        resource_type="workspace_member",
        resource_id=str(user.id),
        workspace_id=ctx.workspace.id,
        actor_user_id=principal.user_id,
        actor_type=principal.actor_type,
        ip_address=request.client.host if request.client else None,
        details={"role": payload.role},
    )
    await db.commit()
    await db.refresh(member)
    return MemberResponse(
        id=member.id,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=member.role,  # type: ignore[arg-type]
        created_at=member.created_at,
    )


@router.delete(
    "/{workspace_id}/members/{member_user_id}",
    response_model=MessageResponse,
    summary="Remove a member from workspace",
)
async def remove_member(
    workspace_id: uuid.UUID,
    member_user_id: uuid.UUID,
    request: Request,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="admin")
    res = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == ctx.workspace.id,
            WorkspaceMember.user_id == member_user_id,
        )
    )
    member = res.scalar_one_or_none()
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    if member.role == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove workspace owner",
        )
    await db.delete(member)
    await record_audit_log(
        db,
        action="member.removed",
        resource_type="workspace_member",
        resource_id=str(member_user_id),
        workspace_id=ctx.workspace.id,
        actor_user_id=principal.user_id,
        actor_type=principal.actor_type,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    return MessageResponse(message="Member removed")


@router.get(
    "/{workspace_id}/api-keys",
    response_model=list[ApiKeyResponse],
    summary="List workspace API keys",
)
async def list_api_keys(
    workspace_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> list[ApiKeyResponse]:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="developer")
    res = await db.execute(
        select(ApiKey)
        .where(ApiKey.workspace_id == ctx.workspace.id)
        .order_by(ApiKey.created_at.desc())
    )
    return [ApiKeyResponse.model_validate(k) for k in res.scalars().all()]


@router.post(
    "/{workspace_id}/api-keys",
    response_model=ApiKeyCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a workspace API key (plaintext key shown once)",
)
async def create_api_key(
    workspace_id: uuid.UUID,
    payload: ApiKeyCreate,
    request: Request,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> ApiKeyCreateResponse:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="admin")
    plaintext, prefix, key_hash = generate_api_key()
    expires_at = (
        datetime.now(UTC) + timedelta(days=payload.expires_in_days)
        if payload.expires_in_days
        else None
    )
    api_key = ApiKey(
        workspace_id=ctx.workspace.id,
        created_by_id=principal.user_id,
        name=payload.name.strip(),
        key_prefix=prefix,
        key_hash=key_hash,
        role=payload.role,
        scopes=payload.scopes,
        expires_at=expires_at,
    )
    db.add(api_key)
    await db.flush()
    await record_audit_log(
        db,
        action="api_key.created",
        resource_type="api_key",
        resource_id=str(api_key.id),
        workspace_id=ctx.workspace.id,
        actor_user_id=principal.user_id,
        actor_type=principal.actor_type,
        ip_address=request.client.host if request.client else None,
        details={"name": api_key.name, "role": api_key.role},
    )
    await db.commit()
    await db.refresh(api_key)

    base = ApiKeyResponse.model_validate(api_key)
    return ApiKeyCreateResponse(**base.model_dump(), plaintext_key=plaintext)


@router.delete(
    "/{workspace_id}/api-keys/{key_id}",
    response_model=MessageResponse,
    summary="Revoke a workspace API key",
)
async def revoke_api_key(
    workspace_id: uuid.UUID,
    key_id: uuid.UUID,
    request: Request,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="admin")
    res = await db.execute(
        select(ApiKey).where(ApiKey.id == key_id, ApiKey.workspace_id == ctx.workspace.id)
    )
    api_key = res.scalar_one_or_none()
    if not api_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
    api_key.revoked_at = datetime.now(UTC)
    await record_audit_log(
        db,
        action="api_key.revoked",
        resource_type="api_key",
        resource_id=str(api_key.id),
        workspace_id=ctx.workspace.id,
        actor_user_id=principal.user_id,
        actor_type=principal.actor_type,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    return MessageResponse(message="API key revoked")


@router.get(
    "/{workspace_id}/audit-logs",
    response_model=list[AuditLogResponse],
    summary="List workspace audit logs",
)
async def list_audit_logs(
    workspace_id: uuid.UUID,
    limit: int = 50,
    principal: AuthPrincipal = Depends(get_auth_principal),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLogResponse]:
    ctx = await resolve_workspace_context(workspace_id, principal, db, min_role="admin")
    safe_limit = min(max(limit, 1), 200)
    res = await db.execute(
        select(AuditLog)
        .where(AuditLog.workspace_id == ctx.workspace.id)
        .order_by(AuditLog.created_at.desc())
        .limit(safe_limit)
    )
    return [AuditLogResponse.model_validate(item) for item in res.scalars().all()]
