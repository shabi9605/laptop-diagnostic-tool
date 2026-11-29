"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import routes_health, routes_reports, routes_scan
from app.collectors.base import HardwareCollector
from app.collectors.registry import PlatformInfo, detect_platform, get_collector
from app.core.config import APP_NAME, APP_VERSION, STATIC_DIR, report_directory
from app.services.report_writer import ReportWriter
from app.services.scan_service import ScanService

LOCAL_HOSTS = ["127.0.0.1", "localhost"]


def create_app(
    platform_info: PlatformInfo | None = None,
    collector: HardwareCollector | None = None,
    writer: ReportWriter | None = None,
) -> FastAPI:
    # Docs are off: Swagger UI loads from a CDN and the app must work offline.
    app = FastAPI(
        title=APP_NAME, version=APP_VERSION, docs_url=None, redoc_url=None, openapi_url=None
    )
    info = platform_info or detect_platform()
    collector = collector or get_collector(info)
    app.state.platform = info
    app.state.writer = writer or ReportWriter(report_directory())
    app.state.scans = ScanService(collector, app.state.writer) if collector else None

    @app.middleware("http")
    async def same_origin_only(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Stop other websites open in the operator's browser from driving the API."""
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).hostname not in LOCAL_HOSTS:
            return JSONResponse({"detail": "Cross-origin requests are not allowed."}, 403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "frame-ancestors 'none'"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    # Added last so it runs first: rejects DNS-rebinding hosts.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)

    for module in (routes_health, routes_scan, routes_reports):
        app.include_router(module.router)
    if STATIC_DIR.is_dir():
        app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="ui")
    return app
