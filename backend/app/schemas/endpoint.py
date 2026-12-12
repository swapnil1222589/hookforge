"""Pydantic schemas for webhook endpoints and signing secrets."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class EndpointCreate(BaseModel):
    workspace_id: uuid.UUID
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    destination_url: str | None = Field(default=None, max_length=2048)
    custom_headers: dict[str, str] = Field(default_factory=dict)
    is_active: bool = True
    require_timestamp: bool = False
    timestamp_tolerance_seconds: int = Field(default=300, ge=30, le=3600)
    max_retries: int = Field(default=5, ge=0, le=10)
    retry_backoff_seconds: list[int] = Field(default_factory=lambda: [0, 5, 30, 120, 600])
    retryable_status_codes: list[int] = Field(
        default_factory=lambda: [408, 429, 500, 502, 503, 504]
    )
    delivery_timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)

    @field_validator("retry_backoff_seconds")
    @classmethod
    def validate_backoff(cls, v: list[int]) -> list[int]:
        if len(v) > 15 or any(x < 0 or x > 86400 for x in v):
            raise ValueError("Invalid retry backoff schedule")
        return v


class EndpointUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    destination_url: str | None = Field(default=None, max_length=2048)
    custom_headers: dict[str, str] | None = None
    is_active: bool | None = None
    require_timestamp: bool | None = None
    timestamp_tolerance_seconds: int | None = Field(default=None, ge=30, le=3600)
    max_retries: int | None = Field(default=None, ge=0, le=10)
    retry_backoff_seconds: list[int] | None = None
    retryable_status_codes: list[int] | None = None
    delivery_timeout_seconds: float | None = Field(default=None, ge=1.0, le=60.0)


class EndpointResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    public_id: str
    workspace_id: uuid.UUID
    name: str
    description: str | None
    destination_url: str | None
    custom_headers: dict[str, str]
    is_active: bool
    require_timestamp: bool
    timestamp_tolerance_seconds: int
    max_retries: int
    retry_backoff_seconds: list[int]
    retryable_status_codes: list[int]
    delivery_timeout_seconds: float
    ingest_url: str
    secret_hint: str | None = None
    secret_version: int | None = None
    created_at: datetime
    updated_at: datetime


class EndpointCreateResponse(EndpointResponse):
    signing_secret: str


class SecretRotateResponse(BaseModel):
    endpoint_id: uuid.UUID
    public_id: str
    secret_hint: str
    secret_version: int
    signing_secret: str
    rotated_at: datetime


class SignedTestCurlRequest(BaseModel):
    payload: dict = Field(default_factory=lambda: {"event": "payment.success", "amount": 4900})
    include_timestamp: bool = True


class SignedTestCurlResponse(BaseModel):
    ingest_url: str
    signature: str
    timestamp: int | None
    payload_json: str
    curl_command: str
