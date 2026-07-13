from __future__ import annotations

import os
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger

sys.path.insert(0, str(Path(__file__).parent.parent / "crawler"))

from db import init_db  # noqa: E402
from celery_app import validate_production_celery  # noqa: E402
from jobs import ProductionQueueUnavailable  # noqa: E402
from api.analytics import router as analytics_router  # noqa: E402
from api.auth import router as auth_router  # noqa: E402
from api.scraper import router as scraper_router  # noqa: E402
from api.videos import router as videos_router  # noqa: E402
from api.watchlists import router as watchlists_router  # noqa: E402
from api.workspaces import router as workspaces_router  # noqa: E402


APP_ENV = os.getenv("APP_ENV", "development").lower()
configured_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "").split(",")
    if origin.strip()
]
if APP_ENV == "production" and not configured_origins:
    raise RuntimeError("CORS_ORIGINS must be configured in production")
if not configured_origins:
    configured_origins = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ]


RATE_LIMIT_MODE = os.getenv("RATE_LIMIT_MODE", "local").strip().lower()
if RATE_LIMIT_MODE not in {"local", "redis"}:
    raise RuntimeError("RATE_LIMIT_MODE must be either 'local' or 'redis'")
if APP_ENV == "production" and RATE_LIMIT_MODE != "redis":
    raise RuntimeError("Production requires RATE_LIMIT_MODE=redis")

RATE_LIMIT_REDIS_URL = os.getenv("RATE_LIMIT_REDIS_URL", "").strip()
if RATE_LIMIT_MODE == "redis" and not RATE_LIMIT_REDIS_URL:
    raise RuntimeError("RATE_LIMIT_REDIS_URL must be configured when RATE_LIMIT_MODE=redis")

try:
    RATE_LIMIT_REQUESTS = int(os.getenv("RATE_LIMIT_REQUESTS_PER_WINDOW", "60"))
    RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
except ValueError as exc:
    raise RuntimeError("Rate limit values must be integers") from exc
if RATE_LIMIT_REQUESTS <= 0 or RATE_LIMIT_WINDOW_SECONDS <= 0:
    raise RuntimeError("Rate limit values must be greater than zero")

try:
    import redis
except ImportError:  # The local limiter remains available without redis-py.
    redis = None


class RateLimitBackendUnavailable(RuntimeError):
    """The explicitly selected Redis limiter cannot serve requests."""


class _LocalRateLimiter:
    """Development-only limiter; its counters are not shared across workers."""

    def __init__(self, limit: int, window_seconds: int):
        self.limit = limit
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._buckets: dict[str, list[float]] = {}

    def allow(self, key: str, now: float | None = None) -> bool:
        current = now if now is not None else time.monotonic()
        with self._lock:
            recent = [
                stamp
                for stamp in self._buckets.get(key, [])
                if current - stamp < self.window_seconds
            ]
            if len(recent) >= self.limit:
                self._buckets[key] = recent
                return False
            recent.append(current)
            self._buckets[key] = recent
            return True


class _RedisRateLimiter:
    """Atomic fixed-window limiter shared by all API workers."""

    _INCREMENT_SCRIPT = """
    local current = redis.call('INCR', KEYS[1])
    if current == 1 then
        redis.call('EXPIRE', KEYS[1], ARGV[1])
    end
    return current
    """

    def __init__(self, url: str, limit: int, window_seconds: int):
        if redis is None:
            raise RuntimeError("redis-py is required when RATE_LIMIT_MODE=redis")
        self.limit = limit
        self.window_seconds = window_seconds
        self.client = redis.Redis.from_url(
            url,
            socket_connect_timeout=1,
            socket_timeout=1,
            health_check_interval=30,
        )

    def validate(self) -> None:
        try:
            self.client.ping()
        except Exception as exc:
            raise RuntimeError(
                "Redis rate-limit backend is unreachable; startup is refusing an unsafe fallback"
            ) from exc

    def allow(self, key: str, now: float | None = None) -> bool:
        current = int(now if now is not None else time.time())
        bucket = current // self.window_seconds
        redis_key = f"tiktok-pulse:rate:{key}:{bucket}"
        try:
            count = int(
                self.client.eval(
                    self._INCREMENT_SCRIPT,
                    1,
                    redis_key,
                    self.window_seconds + 1,
                )
            )
        except Exception as exc:
            raise RateLimitBackendUnavailable from exc
        return count <= self.limit


if RATE_LIMIT_MODE == "redis":
    rate_limiter: Any = _RedisRateLimiter(
        RATE_LIMIT_REDIS_URL,
        RATE_LIMIT_REQUESTS,
        RATE_LIMIT_WINDOW_SECONDS,
    )
else:
    rate_limiter = _LocalRateLimiter(RATE_LIMIT_REQUESTS, RATE_LIMIT_WINDOW_SECONDS)


app = FastAPI(title="TikTok Pulse API", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=configured_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Idempotency-Key",
        "X-Workspace-Id",
        "X-Request-ID",
    ],
)

app.include_router(auth_router)
app.include_router(analytics_router)
app.include_router(videos_router)
app.include_router(scraper_router)
app.include_router(watchlists_router)
app.include_router(workspaces_router)

RATE_LIMITED_PREFIXES = ("/api/auth/", "/api/scraper/")


def _error_response(request: Request, status_code: int, code: str, message: str, details=None, headers=None):
    request_id = getattr(request.state, "request_id", None) or uuid.uuid4().hex
    payload = {"error": {"code": code, "message": message}, "request_id": request_id}
    if details:
        payload["error"]["details"] = details
    response = JSONResponse(status_code=status_code, content=payload, headers=headers)
    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return _error_response(request, exc.status_code, f"HTTP_{exc.status_code}", message, None if isinstance(exc.detail, str) else exc.detail, exc.headers)


@app.exception_handler(ProductionQueueUnavailable)
async def production_queue_handler(request: Request, exc: ProductionQueueUnavailable):
    return _error_response(request, 503, "QUEUE_UNAVAILABLE", str(exc))


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return _error_response(request, 422, "VALIDATION_ERROR", "Request validation failed", exc.errors())


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    request.state.request_id = request_id
    if request.url.path.startswith(RATE_LIMITED_PREFIXES):
        key = f"{request.client.host if request.client else 'unknown'}:{request.url.path}"
        try:
            allowed = rate_limiter.allow(key)
        except RateLimitBackendUnavailable:
            logger.exception("Rate-limit backend unavailable request_id={}", request_id)
            return _error_response(
                request,
                503,
                "RATE_LIMIT_BACKEND_UNAVAILABLE",
                "Rate-limit service is temporarily unavailable",
                headers={"Retry-After": "5"},
            )
        if not allowed:
            return _error_response(
                request,
                429,
                "RATE_LIMITED",
                "Rate limit exceeded",
                headers={"Retry-After": str(RATE_LIMIT_WINDOW_SECONDS)},
            )
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled request error request_id={} path={}", request_id, request.url.path)
        raise
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "{} {} -> {} in {:.0f}ms request_id={}",
        request.method,
        request.url.path,
        response.status_code,
        (time.perf_counter() - started) * 1000,
        request_id,
    )
    return response


@app.on_event("startup")
def startup():
    init_db()
    validate_production_celery()
    if RATE_LIMIT_MODE == "redis":
        rate_limiter.validate()
    else:
        logger.warning(
            "RATE_LIMIT_MODE=local is enabled. Counters are process-local and do not "
            "protect multiple API workers."
        )


@app.get("/")
def root():
    return {"message": "TikTok Pulse API is running", "version": app.version}


@app.get("/health/live")
def health_live():
    return {"status": "ok"}


@app.get("/health/ready")
def health_ready():
    init_db()
    return {"status": "ready"}
