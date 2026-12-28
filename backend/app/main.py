"""project_gotcha API entrypoint: routers, logging middleware, error handlers, CORS, health, job recovery."""

import logging
import threading
import time
import traceback
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException
from starlette.middleware.base import BaseHTTPMiddleware

from app.api import analysis, banks, employees, exports, me, uploads
from app.api.errors import error_response, log_path
from app.config import get_settings
from app.deps import limiter

VERSION = "0.1.0"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("gotcha")

settings = get_settings()


def recover_jobs() -> None:
    """Startup recovery (FR-005, DEC-006): requeue expired leases and run anything left queued."""
    from app.api.common import get_repository
    from app.services.jobs import JobRunner

    try:
        ran = JobRunner.from_settings(get_repository(), settings).recover()
        logger.info("Startup recovery: %d job(s) run", len(ran))
    except Exception as exc:  # noqa: BLE001 - never stop the API from starting
        logger.error("Startup recovery failed (%s)", type(exc).__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    threading.Thread(target=recover_jobs, name="job-recovery", daemon=True).start()
    yield


app = FastAPI(title="Gotcha API", description="Payroll fraud auditor", version=VERSION, lifespan=lifespan)
app.state.limiter = limiter  # endpoints opt in with @limiter.limit(UPLOAD_LIMIT) etc. (NFR-011)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,  # bearer tokens, not cookies
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition"],  # the payee-list download's filename (PRO-54)
)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log `METHOD /path -> status (Xms)`. Paths only: never query strings or bodies."""

    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            ms = (time.perf_counter() - start) * 1000
            logger.error("%s %s -> 500 (%.1fms) [unhandled]", request.method, log_path(request), ms)
            raise
        ms = (time.perf_counter() - start) * 1000
        logger.info("%s %s -> %s (%.1fms)", request.method, log_path(request), response.status_code, ms)
        return response


app.add_middleware(RequestLoggingMiddleware)

# Multipart framing adds a little to the file itself; anything beyond this is refused unread.
MULTIPART_OVERHEAD = 1024 * 1024


@app.middleware("http")
async def upload_size_guard(request: Request, call_next):
    """Refuse an oversized upload by its Content-Length, before the body is spooled (FR-001).

    The streaming cap in the endpoint still applies to requests without the header.
    """
    if request.method == "POST" and request.url.path == "/api/uploads":
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > settings.max_upload_bytes + MULTIPART_OVERHEAD:
            return error_response(request, 413, f"The file is larger than {settings.max_upload_mb} MB")
    return await call_next(request)


for module in (uploads, analysis, employees, exports, banks, me):
    app.include_router(module.router)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    return error_response(request, exc.status_code, exc.detail, headers=getattr(exc, "headers", None))


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return error_response(request, 429, "Too many requests, try again shortly", headers={"Retry-After": "60"})


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Report where the problem is, never the submitted value (it may be personal data).
    errors = [{"loc": e.get("loc"), "msg": e.get("msg"), "type": e.get("type")} for e in exc.errors()]
    return error_response(request, 422, errors)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Generic message plus an error_id that matches the server log entry."""
    error_id = str(uuid.uuid4())
    # Type and stack locations only: messages from DB/pandas errors can echo row values.
    frames = traceback.extract_tb(exc.__traceback__)
    where = " <- ".join(f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno}:{f.name}" for f in reversed(frames[-5:]))
    logger.error(
        "Unhandled %s [error_id=%s] on %s %s at %s",
        type(exc).__name__,
        error_id,
        request.method,
        log_path(request),
        where,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "status_code": 500, "error_id": error_id},
    )


@app.get("/")
async def root():
    return {"service": "gotcha-api", "version": VERSION}


@app.get("/api/health")
def health_check():
    squad_mode = "mock" if settings.mock_squad else "live"
    try:
        from app.db.client import get_supabase

        get_supabase().table("uploads").select("id").limit(1).execute()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Health check: database ping failed (%s)", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "database": "error", "squad_mode": squad_mode, "version": VERSION},
        )
    return {"status": "healthy", "database": "connected", "squad_mode": squad_mode, "version": VERSION}
