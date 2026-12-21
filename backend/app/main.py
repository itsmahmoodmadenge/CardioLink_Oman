"""CardioLink Oman API entrypoint."""

import time
import uuid
from collections.abc import Awaitable, Callable

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import engine
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.break_glass.router import router as break_glass_router
from app.modules.devices.router import catalog_router
from app.modules.devices.router import router as devices_router
from app.modules.hospitals.router import router as hospitals_router
from app.modules.patients.router import router as patients_router
from app.modules.users.router import router as users_router

DESCRIPTION = """
CardioLink Oman: multi-vendor CIED information management platform (foundation release).

**Clinical safety notice.** This API manages information for clinician-supervised review.
It does not program devices, control therapy, or make diagnoses. No manufacturer integration
is active; all vendor integrations are **PENDING** official authorization.
"""


def create_app() -> FastAPI:
    settings = get_settings()
    settings.assert_production_safe()
    configure_logging(settings.log_level)
    log = structlog.get_logger("http")

    app = FastAPI(
        title=settings.app_name, version="0.1.0", description=DESCRIPTION,
        openapi_url=f"{settings.api_prefix}/openapi.json", docs_url="/docs", redoc_url="/redoc",
    )
    install_error_handlers(app)
    if settings.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                           allow_credentials=False, allow_methods=["*"],
                           allow_headers=["Authorization", "Content-Type"])

    @app.middleware("http")
    async def request_context(request: Request,
                              call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        rid = request.headers.get("x-request-id") or str(uuid.uuid4())
        rid = rid[:64]
        request.state.request_id = rid
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=rid)
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        if settings.environment == "production":
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        # Path template only (no query string, which may contain search terms).
        route = request.scope.get("route")
        log.info("request", method=request.method,
                 path=getattr(route, "path", "unmatched"), status=response.status_code,
                 duration_ms=round((time.perf_counter() - start) * 1000, 1))
        return response

    @app.get("/health", tags=["Ops"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", tags=["Ops"])
    def ready() -> dict[str, str]:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ready", "database": "ok"}

    prefix = settings.api_prefix
    for r in (auth_router, users_router, hospitals_router, patients_router, catalog_router,
              devices_router, break_glass_router, audit_router):
        app.include_router(r, prefix=prefix)
    return app


app = create_app()
