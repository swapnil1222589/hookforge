"""Shared Pydantic schemas."""

from pydantic import BaseModel


class MessageResponse(BaseModel):
    """Simple status message response."""

    message: str


class PaginatedResponse[T](BaseModel):
    """Generic paginated list response."""

    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int
