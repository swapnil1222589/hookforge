"""Schemas for events, deliveries, attempts, replay, and analytics."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DeliveryAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    delivery_id: uuid.UUID
    attempt_number: int
    request_headers: dict[str, str]
    response_status: int | None
    response_headers: dict[str, str] | None
    response_body: str | None
    duration_ms: int
    success: bool
    error_message: str | None
    attempted_at: datetime


class RetryJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    delivery_id: uuid.UUID
    attempt_number: int
    status: str
    scheduled_for: datetime
    started_at: datetime | None
    completed_at: datetime | None
    error_message: str | None


class DeliveryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    event_id: uuid.UUID
    endpoint_id: uuid.UUID
    destination_url: str
    is_replay: bool
    replay_source_event_id: uuid.UUID | None
    status: str
    attempt_count: int
    max_attempts: int
    last_http_status: int | None
    last_error: str | None
    next_retry_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DeliveryDetailResponse(DeliveryResponse):
    attempts: list[DeliveryAttemptResponse] = Field(default_factory=list)
    retry_jobs: list[RetryJobResponse] = Field(default_factory=list)


class EventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    public_id: str
    workspace_id: uuid.UUID
    endpoint_id: uuid.UUID
    event_type: str
    payload_size_bytes: int
    signature_valid: bool
    signature_error: str | None
    processing_status: str
    delivery_status: str
    retry_count: int
    replay_of_event_id: uuid.UUID | None
    source_ip: str | None
    received_at: datetime


class EventDetailResponse(EventResponse):
    raw_body: str
    payload_json: Any
    headers: dict[str, str]
    deliveries: list[DeliveryDetailResponse] = Field(default_factory=list)


class ReplayRequest(BaseModel):
    destination_endpoint_id: uuid.UUID | None = None


class ReplayResponse(BaseModel):
    original_event_id: uuid.UUID
    delivery: DeliveryDetailResponse


class TimeSeriesPoint(BaseModel):
    bucket: str
    events: int
    succeeded: int
    failed: int


class StatusCount(BaseModel):
    status_group: str
    count: int


class EndpointActivityItem(BaseModel):
    endpoint_id: uuid.UUID
    endpoint_name: str
    public_id: str
    event_count: int
    success_rate: float


class RecentErrorItem(BaseModel):
    delivery_id: uuid.UUID
    event_id: uuid.UUID
    endpoint_id: uuid.UUID
    http_status: int | None
    error: str
    occurred_at: datetime


class AnalyticsOverviewResponse(BaseModel):
    total_events: int
    successful_deliveries: int
    failed_deliveries: int
    pending_retries: int
    delivery_success_rate: float
    failure_rate: float
    avg_response_time_ms: float
    retry_frequency: float
    events_over_time: list[TimeSeriesPoint]
    response_distribution: list[StatusCount]
    active_endpoints: list[EndpointActivityItem]
    recent_errors: list[RecentErrorItem]
