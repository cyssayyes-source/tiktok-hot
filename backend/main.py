from __future__ import annotations

import os
import sys
import threading
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger

sys.path.insert(0, str(Path(__file__).parent.parent / "crawler"))

from db import init_db  # noqa: E402
from api.analytics import router as analytics_router  # noqa: E402
from api.auth import router as auth_router  # noqa: E402
from api.scraper import router as scraper_router  # noqa: E402
from api.videos import router as videos_router  # noqa: E402
from api.watchlists import router as watchlists_router  # noqa: E402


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


app = FastAPI(title="TikTok Pulse API", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=configured_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Workspace-Id", "X-Request-ID"],
)

app.include_router(auth_router)
app.include_router(analytics_router)
app.include_router(videos_router)
app.include_router(scraper_router)
app.include_router(watchlists_router)

_rate_lock = threading.Lock()
_rate_buckets: dict[str, list[float]] = {}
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


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return _error_response(request, 422, "VALIDATION_ERROR", "Request validation failed", exc.errors())


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    request.state.request_id = request_id
    if request.url.path.startswith(RATE_LIMITED_PREFIXES):
        key = f"{request.client.host if request.client else 'unknown'}:{request.url.path}"
        now = time.monotonic()
        with _rate_lock:
            recent = [stamp for stamp in _rate_buckets.get(key, []) if now - stamp < 60]
            if len(recent) >= 60:
                return _error_response(request, 429, "RATE_LIMITED", "Rate limit exceeded", headers={"Retry-After": "60"})
            recent.append(now)
            _rate_buckets[key] = recent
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
