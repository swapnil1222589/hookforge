"""Rate limiting and security headers middleware."""

import time
from collections import defaultdict, deque

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
  
from app.core.config import get_settings


class InMemoryRateLimiter:
    """Sliding-window in-memory rate limiter keyed by client IP and route bucket."""

    def __init__(self, max_requests: int, window_seconds: int = 60) -> None: 
        self.max_requests = max_requests 
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._buckets[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            retry_after = max(1, int(bucket[0] + self.window_seconds - now))
            return False, retry_after 
        bucket.append(now)
        return True, 0

    def reset(self) -> None:
        self._buckets.clear()


rate_limiter = InMemoryRateLimiter(max_requests=get_settings().RATE_LIMIT_PER_MINUTE)


class SecurityAndRateLimitMiddleware(BaseHTTPMiddleware):
    """Add security response headers and enforce per-IP rate limits."""

    async def dispatch(self, request: Request, call_next) -> Response:
        settings = get_settings()
        path = request.url.path

        if not path.startswith("/health/") and settings.ENVIRONMENT != "test":  
            client_ip = request.client.host if request.client else "unknown"
            bucket_prefix = "auth" if path.startswith(f"{settings.API_V1_PREFIX}/auth") else "api"
            allowed, retry_after = rate_limiter.allow(f"{bucket_prefix}:{client_ip}")
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Please retry later."},
                    headers={"Retry-After": str(retry_after)},
                )

        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        return response
