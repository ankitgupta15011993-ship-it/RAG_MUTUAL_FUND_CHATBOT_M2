"""FastAPI application: startup index load, API routes, and static UI."""

from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.limits import IpRateLimiter, client_ip
from app.api.routes import GENERIC_ERROR, GENERIC_INVALID, router
from app.api.security import SECURITY_HEADERS
from app.config import ROOT_DIR, Settings, get_settings
from app.llm.base import LLMClient, get_llm_client
from app.pipeline.orchestrator import AnswerCache

log = logging.getLogger(__name__)
WEB_DIR = ROOT_DIR / "web"
MAX_REQUEST_BYTES = 4096


def _apply_headers(response):
    for key, value in SECURITY_HEADERS.items():
        response.headers.setdefault(key, value)
    return response


def create_app(
    *,
    store=None,
    llm: LLMClient | None = None,
    settings: Settings | None = None,
    load_index: bool = True,
    limiter: IpRateLimiter | None = None,
    cache: AnswerCache | None = None,
) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if app.state.store is None and app.state.load_index:
            try:
                from app.index.store import load_or_build
                app.state.store = load_or_build(app.state.settings)
            except Exception:
                log.exception("Index could not be loaded or rebuilt")
                app.state.store = None
        yield
        loaded = app.state.store
        closer = getattr(loaded, "close", None)
        if callable(closer) and app.state.load_index:
            closer()

    app = FastAPI(title="Mutual Fund FAQ Assistant", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.settings = settings
    app.state.store = store
    app.state.load_index = load_index
    app.state.llm = llm or get_llm_client(settings)
    app.state.cache = cache or AnswerCache()
    app.state.limiter = limiter or IpRateLimiter(
        settings.rate_limit_per_minute, settings.rate_limit_per_day
    )

    @app.middleware("http")
    async def observe_and_limit(request: Request, call_next):
        request.state.request_id = uuid.uuid4().hex
        request.state.client_ip = client_ip(request)
        length = request.headers.get("content-length")
        if length is not None:
            try:
                size = int(length)
            except ValueError:
                size = MAX_REQUEST_BYTES + 1
            if size > MAX_REQUEST_BYTES:
                response = JSONResponse(status_code=413, content={"detail": GENERIC_INVALID})
                return _apply_headers(response)
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return _apply_headers(response)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _exc: RequestValidationError):
        return _apply_headers(JSONResponse(status_code=422, content={"detail": GENERIC_INVALID}))

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException):
        detail = exc.detail if isinstance(exc.detail, str) else GENERIC_ERROR
        if exc.status_code == 422:
            detail = GENERIC_INVALID
        return _apply_headers(JSONResponse(status_code=exc.status_code, content={"detail": detail}))

    @app.exception_handler(Exception)
    async def unhandled(_request: Request, _exc: Exception):
        log.exception("Unhandled server error")
        return _apply_headers(JSONResponse(status_code=500, content={"detail": GENERIC_ERROR}))

    app.include_router(router)

    @app.get("/")
    def index():
        return FileResponse(WEB_DIR / "index.html")

    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    return app


app = create_app()
