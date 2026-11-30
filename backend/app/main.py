"""AgriMind AI - FastAPI application entry point.

Startup never seeds users or business data. Schema changes are applied with
Alembic (``alembic upgrade head``), not at startup.
"""
from __future__ import annotations

import asyncio
import contextlib
import hmac
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging_setup import configure_logging
from app.core.security import ACCESS_COOKIE, CSRF_COOKIE, CSRF_HEADER, REFRESH_COOKIE
from app.routers import admin, ai, auth, buyer, crop_cycles, dashboard, farms, files, marketplace, profile, records

configure_logging()
log = logging.getLogger("agrimind")
settings = get_settings()

CSRF_EXEMPT = {
    "/api/auth/login", "/api/auth/register/farmer", "/api/auth/register/buyer", "/api/auth/verify-email",
    "/api/auth/resend-verification", "/api/auth/forgot-password", "/api/auth/reset-password", "/api/auth/logout",
}
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


async def _reminder_loop() -> None:
    from app.services.reminders import run_reminders

    while True:
        try:
            db = SessionLocal()
            try:
                await asyncio.to_thread(run_reminders, db)
            finally:
                db.close()
        except Exception:  # pragma: no cover
            log.exception("Reminder job failed")
        await asyncio.sleep(15 * 60)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    task = None
    if settings.APP_ENV != "test" and settings.ENABLE_SCHEDULER:
        task = asyncio.create_task(_reminder_loop())
    log.info("AgriMind AI started (env=%s). No demo data is created.", settings.APP_ENV)
    yield
    if task:
        task.cancel()


app = FastAPI(
    title="AgriMind AI API",
    version="1.0.0",
    description="Agricultural intelligence and farmer-buyer marketplace platform.",
    lifespan=lifespan,
    docs_url="/api/docs" if not settings.is_production else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if not settings.is_production else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", CSRF_HEADER, "Authorization"],
)


@app.middleware("http")
async def csrf_and_headers(request: Request, call_next):
    # Double-submit CSRF check for cookie-authenticated, state-changing requests.
    if (
        request.method in UNSAFE
        and request.url.path.startswith("/api/")
        and request.url.path not in CSRF_EXEMPT
        and (request.cookies.get(ACCESS_COOKIE) or request.cookies.get(REFRESH_COOKIE))
    ):
        cookie = request.cookies.get(CSRF_COOKIE) or ""
        header = request.headers.get(CSRF_HEADER) or ""
        if not cookie or not hmac.compare_digest(cookie, header):
            return JSONResponse(status_code=403, content={"detail": "CSRF validation failed. Refresh the page and try again."})
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(self)")
    if settings.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    errors = []
    for e in exc.errors():
        loc = ".".join(str(p) for p in e.get("loc", []) if p not in ("body", "query", "path"))
        msg = str(e.get("msg", "Invalid value")).removeprefix("Value error, ")
        errors.append({"field": loc, "message": msg})
    return JSONResponse(status_code=422, content={"detail": "Please correct the highlighted fields.", "errors": errors})


@app.exception_handler(StarletteHTTPException)
async def http_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=getattr(exc, "headers", None))


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "An unexpected error occurred. It has been logged."})


@app.get("/api/health", tags=["system"])
def health():
    return {"status": "ok", "app": settings.APP_NAME, "env": settings.APP_ENV}


for r in (auth.router, profile.router, farms.router, crop_cycles.router, records.router, files.router,
          marketplace.router, buyer.router, admin.router, dashboard.router, ai.router):
    app.include_router(r, prefix=settings.API_PREFIX)
