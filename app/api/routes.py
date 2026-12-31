"""HTTP routes for health, UI config, and questions."""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.models import AskRequest, AskResponse
from app.pipeline.formatter import pii_blocked_response, ui_text
from app.pipeline.orchestrator import answer_question
from app.sources import get_registry

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1")

GENERIC_INVALID = "Please enter a valid question."
GENERIC_LIMIT = "Please retry shortly."
GENERIC_UNAVAILABLE = "Service unavailable."
GENERIC_ERROR = "Something went wrong. Please try again."


def _unavailable() -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": GENERIC_UNAVAILABLE})


@router.get("/health")
def health(request: Request):
    store = getattr(request.app.state, "store", None)
    if store is None:
        return _unavailable()
    snapshot = getattr(store, "snapshot", None)
    meta = getattr(snapshot, "meta", None)
    snapshot_id = getattr(meta, "snapshot_id", None)
    return {"status": "ok", "snapshot_id": snapshot_id}


@router.get("/config")
def config():
    registry = get_registry()
    ui = ui_text()
    blocked = pii_blocked_response(registry)
    return {
        **ui,
        "max_question_chars": request_max_chars(),
        "schemes": [{"id": scheme.id, "name": scheme.name} for scheme in registry.schemes],
        "pii_blocked": blocked.model_dump(mode="json"),
    }


def request_max_chars() -> int:
    from app.config import get_settings
    return get_settings().max_question_chars


@router.post("/ask")
def ask(payload: AskRequest, request: Request):
    request_id = getattr(request.state, "request_id", uuid.uuid4().hex)
    started = time.perf_counter()
    limiter = request.app.state.limiter
    ip = getattr(request.state, "client_ip", "unknown")
    if not limiter.allow(ip):
        log.info("request_id=%s path=/ask status=429", request_id)
        return JSONResponse(status_code=429, content={"detail": GENERIC_LIMIT})

    store = getattr(request.app.state, "store", None)
    if store is None:
        log.info("request_id=%s path=/ask status=503", request_id)
        return _unavailable()

    question = payload.question.strip()
    if not question:
        return JSONResponse(status_code=422, content={"detail": GENERIC_INVALID})

    try:
        response: AskResponse = answer_question(
            question,
            store,
            request.app.state.llm,
            request.app.state.settings,
            cache=request.app.state.cache,
            registry=get_registry(),
        )
    except Exception:
        log.exception("request_id=%s path=/ask status=500", request_id)
        return JSONResponse(status_code=500, content={"detail": GENERIC_ERROR})

    latency_ms = int((time.perf_counter() - started) * 1000)
    log.info(
        "request_id=%s response_type=%s latency_ms=%s",
        request_id, response.type, latency_ms,
    )
    return response.model_dump(mode="json")
