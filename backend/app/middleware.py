import asyncio
import time
from collections import defaultdict, deque

from redis.asyncio import Redis
from redis.exceptions import RedisError
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import get_settings

_RATE_LIMITED_PATHS = {
    "/api/auth/login": (10, 60),
    "/api/auth/register": (10, 60),
    "/api/auth/refresh": (20, 60),
    "/api/documents/upload": (15, 60),
    "/api/research": (30, 60),
}
_requests: dict[str, deque[float]] = defaultdict(deque)
_lock = asyncio.Lock()
_redis = Redis.from_url(get_settings().celery_broker_url, decode_responses=True)


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        limit_config = _RATE_LIMITED_PATHS.get(request.url.path)
        if limit_config is None:
            return await call_next(request)
        limit, window_seconds = limit_config
        client_ip = request.client.host if request.client else "unknown"
        key = f"cortex:rate:{request.url.path}:{client_ip}"
        try:
            if get_settings().task_queue_enabled:
                count = await _redis.incr(key)
                if count == 1:
                    await _redis.expire(key, window_seconds)
            else:
                now = time.monotonic()
                async with _lock:
                    bucket = _requests[key]
                    while bucket and bucket[0] <= now - window_seconds:
                        bucket.popleft()
                    count = len(bucket) + 1
                    if count <= limit:
                        bucket.append(now)
                    if not bucket:
                        _requests.pop(key, None)
            if count > limit:
                return JSONResponse(
                    {"detail": "Too many requests. Wait a minute and try again."},
                    status_code=429,
                    headers={"Retry-After": str(window_seconds)},
                )
        except (RedisError, OSError, TimeoutError):
            return JSONResponse(
                {"detail": "The rate-limit service is unavailable. Try again shortly."},
                status_code=503,
            )
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if get_settings().environment.lower() in {"production", "prod"}:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response
