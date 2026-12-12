"""Webhook endpoint and signing secret ORM models."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


DEFAULT_RETRY_BACKOFF = [0, 5, 30, 120, 600]
DEFAULT_RETRYABLE_STATUSES = [408, 429, 500, 502, 503, 504]


class Endpoint(Base):
    """Webhook endpoint configuration."""

    __tablename__ = "endpoints"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    public_id: Mapped[str] = mapped_column(String(48), unique=True, index=True, nullable=False)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    destination_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    custom_headers: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    require_timestamp: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    timestamp_tolerance_seconds: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    retry_backoff_seconds: Mapped[list[int]] = mapped_column(
        JSON, default=lambda: list(DEFAULT_RETRY_BACKOFF), nullable=False
    )
    retryable_status_codes: Mapped[list[int]] = mapped_column(
        JSON, default=lambda: list(DEFAULT_RETRYABLE_STATUSES), nullable=False
    )
    delivery_timeout_seconds: Mapped[float] = mapped_column(Float, default=10.0, nullable=False)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    workspace = relationship("Workspace", back_populates="endpoints")
    secrets = relationship(
        "EndpointSecret", back_populates="endpoint", cascade="all, delete-orphan"
    )
    events = relationship("Event", back_populates="endpoint", cascade="all, delete-orphan")


class EndpointSecret(Base):
    """Envelope-encrypted signing secret for an endpoint."""

    __tablename__ = "endpoint_secrets"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    endpoint_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("endpoints.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    encrypted_secret: Mapped[str] = mapped_column(Text, nullable=False)
    wrapped_dek: Mapped[str] = mapped_column(Text, nullable=False)
    secret_hint: Mapped[str] = mapped_column(String(16), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    endpoint = relationship("Endpoint", back_populates="secrets")
