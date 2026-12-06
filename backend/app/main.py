"""project_gotcha API entrypoint: logging middleware, error handlers, CORS, health."""

import logging
import time
import traceback
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import get_settings
from app.deps import limiter

VERSION = "0.1.0"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("gotcha")

settings = get_settings()

app = FastAPI(title="Gotcha API", description="Payroll fraud auditor", version=VERSION)
app.state.limiter = limiter  # endpoints opt in with @limiter.limit(UPLOAD_LIMIT) etc. (NFR-011)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,  # bearer tokens, not cookies
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log `METHOD /path -> status (Xms)`. Paths only: never query strings or bodies."""

    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            ms = (time.perf_counter() - start) * 1000
            logger.error("%s %s -> 500 (%.1fms) [unhandled]", request.method, request.url.path, ms)
            raise
        ms = (time.perf_counter() - start) * 1000
        logger.info("%s %s -> %s (%.1fms)", request.method, request.url.path, response.status_code, ms)
        return response


app.add_middleware(RequestLoggingMiddleware)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "status_code": exc.status_code},
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content={"detail": "Too many requests, try again shortly", "status_code": 429},
        headers={"Retry-After": "60"},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Report where the problem is, never the submitted value (it may be personal data).
    errors = [{"loc": e.get("loc"), "msg": e.get("msg"), "type": e.get("type")} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors, "status_code": 422})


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
        request.url.path,
        where,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "error_id": error_id},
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
