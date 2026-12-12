"""Workspace, membership, API key, and audit log schemas."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

WorkspaceRole = Literal["owner", "admin", "developer", "viewer"]


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str | None = Field(default=None, min_length=2, max_length=120, pattern=r"^[a-z0-9-]+$")
    retention_days: int = Field(default=30, ge=1, le=3650)


class WorkspaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    retention_days: int | None = Field(default=None, ge=1, le=3650)


class WorkspaceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    owner_id: uuid.UUID
    retention_days: int
    role: WorkspaceRole | None = None
    created_at: datetime
    updated_at: datetime


class MemberAddRequest(BaseModel):
    email: EmailStr
    role: Literal["admin", "developer", "viewer"] = "developer"


class MemberUpdateRequest(BaseModel):
    role: Literal["admin", "developer", "viewer"]


class MemberResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    role: WorkspaceRole
    created_at: datetime


class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    role: Literal["admin", "developer", "viewer"] = "developer"
    scopes: list[str] = Field(default_factory=lambda: ["endpoints:read", "events:read"])
    expires_in_days: int | None = Field(default=None, ge=1, le=365)


class ApiKeyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    key_prefix: str
    role: WorkspaceRole
    scopes: list[str]
    last_used_at: datetime | None
    expires_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class ApiKeyCreateResponse(ApiKeyResponse):
    plaintext_key: str


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    actor_type: str
    action: str
    resource_type: str
    resource_id: str | None
    details: dict
    ip_address: str | None
    created_at: datetime
