"""Authentication, token rotation, user profile, and password reset endpoints."""

import re
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models.user import RefreshToken, User
from app.models.workspace import Workspace, WorkspaceMember
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PasswordResetRequestResponse,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UpdateProfileRequest,
    UserResponse,
)
from app.schemas.common import MessageResponse
from app.security.jwt import create_access_token, generate_opaque_token, hash_token
from app.security.password import hash_password, needs_rehash, verify_password
from app.services.audit import record_audit_log

router = APIRouter(prefix="/auth", tags=["auth"])


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "workspace"


async def _issue_token_pair(
    db: AsyncSession,
    user: User,
    family_id: uuid.UUID | None = None,
) -> tuple[str, str, RefreshToken]:
    settings = get_settings()
    access_token = create_access_token(user.id, user.email)
    raw_refresh = generate_opaque_token(48)
    refresh_row = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        family_id=family_id or uuid.uuid4(),
        is_revoked=False,
        expires_at=datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(refresh_row)
    await db.flush()
    return access_token, raw_refresh, refresh_row


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account and default workspace",
)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    email_norm = payload.email.strip().lower()
    existing = await db.execute(select(User).where(User.email == email_norm))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        is_active=True,
        is_verified=False,
    )
    db.add(user)
    await db.flush()

    # Create a default personal workspace so new users are immediately productive
    base_slug = _slugify(payload.full_name.split()[0])
    workspace_slug = f"{base_slug}-{str(user.id)[:8]}"
    workspace = Workspace(
        name=f"{payload.full_name.strip()}'s Workspace",
        slug=workspace_slug,
        owner_id=user.id,
        retention_days=30,
    )
    db.add(workspace)
    await db.flush()

    db.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))

    access_token, raw_refresh, _ = await _issue_token_pair(db, user)
    client_ip = request.client.host if request.client else None
    await record_audit_log(
        db,
        action="user.registered",
        resource_type="user",
        resource_id=str(user.id),
        workspace_id=workspace.id,
        actor_user_id=user.id,
        ip_address=client_ip,
    )
    await db.commit()
    await db.refresh(user)

    settings = get_settings()
    return TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


@router.post("/login", response_model=TokenResponse, summary="Authenticate and obtain tokens")
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    email_norm = payload.email.strip().lower()
    result = await db.execute(select(User).where(User.email == email_norm))
    user = result.scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    access_token, raw_refresh, _ = await _issue_token_pair(db, user)
    client_ip = request.client.host if request.client else None
    await record_audit_log(
        db,
        action="user.logged_in",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        ip_address=client_ip,
    )
    await db.commit()
    await db.refresh(user)

    settings = get_settings()
    return TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Rotate refresh token and issue a new token pair",
)
async def refresh_tokens(
    payload: RefreshRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    token_hash = hash_token(payload.refresh_token)
    result = await db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    existing_token = result.scalar_one_or_none()

    if not existing_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    now = datetime.now(UTC)
    exp = (
        existing_token.expires_at
        if existing_token.expires_at.tzinfo is not None
        else existing_token.expires_at.replace(tzinfo=UTC)
    )

    # Reuse detection: if a rotated/revoked token is presented again, revoke the entire token family
    if existing_token.is_revoked:
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == existing_token.family_id)
            .values(is_revoked=True)
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected; session family revoked",
        )

    if exp <= now:
        existing_token.is_revoked = True
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired",
        )

    user_result = await db.execute(select(User).where(User.id == existing_token.user_id))
    user = user_result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive",
        )

    access_token, new_raw_refresh, new_refresh_row = await _issue_token_pair(
        db, user, family_id=existing_token.family_id
    )
    existing_token.is_revoked = True
    existing_token.replaced_by_id = new_refresh_row.id
    await db.commit()

    settings = get_settings()
    return TokenResponse(
        access_token=access_token,
        refresh_token=new_raw_refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


@router.post("/logout", response_model=MessageResponse, summary="Revoke refresh token(s)")
async def logout(
    payload: LogoutRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    if payload.refresh_token:
        token_hash = hash_token(payload.refresh_token)
        result = await db.execute(
            select(RefreshToken).where(
                RefreshToken.token_hash == token_hash,
                RefreshToken.user_id == current_user.id,
            )
        )
        token_row = result.scalar_one_or_none()
        if token_row:
            await db.execute(
                update(RefreshToken)
                .where(RefreshToken.family_id == token_row.family_id)
                .values(is_revoked=True)
            )
    else:
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == current_user.id)
            .values(is_revoked=True)
        )
    await db.commit()
    return MessageResponse(message="Logged out successfully")


@router.get("/me", response_model=UserResponse, summary="Get authenticated user profile")
async def get_profile(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.patch("/me", response_model=UserResponse, summary="Update authenticated user profile")
async def update_profile(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    current_user.full_name = payload.full_name.strip()
    await db.commit()
    await db.refresh(current_user)
    return UserResponse.model_validate(current_user)


@router.post(
    "/password-reset/request",
    response_model=PasswordResetRequestResponse,
    summary="Initiate a password reset flow",
)
async def request_password_reset(
    payload: PasswordResetRequest,
    db: AsyncSession = Depends(get_db),
) -> PasswordResetRequestResponse:
    settings = get_settings()
    email_norm = payload.email.strip().lower()
    result = await db.execute(select(User).where(User.email == email_norm))
    user = result.scalar_one_or_none()
    debug_token: str | None = None

    if user and user.is_active:
        raw_token = generate_opaque_token(32)
        user.reset_token_hash = hash_token(raw_token)
        user.reset_token_expires_at = datetime.now(UTC) + timedelta(minutes=30)
        await db.commit()
        if settings.ENVIRONMENT in {"development", "test"}:
            debug_token = raw_token

    return PasswordResetRequestResponse(
        message="If an account exists for that email, a password reset token has been issued.",
        debug_reset_token=debug_token,
    )


@router.post(
    "/password-reset/confirm",
    response_model=MessageResponse,
    summary="Complete password reset using reset token",
)
async def confirm_password_reset(
    payload: PasswordResetConfirmRequest,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    token_hash = hash_token(payload.token)
    result = await db.execute(select(User).where(User.reset_token_hash == token_hash))
    user = result.scalar_one_or_none()
    if not user or not user.reset_token_expires_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token",
        )

    exp = (
        user.reset_token_expires_at
        if user.reset_token_expires_at.tzinfo is not None
        else user.reset_token_expires_at.replace(tzinfo=UTC)
    )
    if exp <= datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token",
        )

    user.password_hash = hash_password(payload.new_password)
    user.reset_token_hash = None
    user.reset_token_expires_at = None
    # Revoke all existing refresh tokens on password reset
    await db.execute(
        update(RefreshToken).where(RefreshToken.user_id == user.id).values(is_revoked=True)
    )
    await db.commit()
    return MessageResponse(message="Password updated successfully")
