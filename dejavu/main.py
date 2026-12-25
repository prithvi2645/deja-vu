"""Deja Vu HTTP API.

Eight endpoints. Seven are the product; `/debug/advance-time` is a development
utility - a 30-day half-life is impossible to observe in a short session, so the
engine exposes a way to fast-forward the clock and watch decay actually happen.

The capture path is synchronous and entirely local, so a capture never waits on the
network. The Memcode write-through runs in a background task and is fire-and-forget
by design: its ingest queue can run 40 seconds, which is fine for durable recall
and fatal on a critical path.
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path
import time
from typing import Any

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, consolidate, embeddings, llm, memcode, relevance
from .fingerprint import extract, probe_fingerprint
from .store import Memory, MemoryStore

app = FastAPI(
    title="Deja Vu",
    description="You've been here before. Now it tells you.",
    version="0.1.0",
)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)

# The interface calls the engine under /api (Vite proxies and strips it in development).
# Accepting the prefix here as well lets one process serve both, which is what the
# Docker image does.
@app.middleware("http")
async def _accept_api_prefix(request, call_next):
    path = request.scope["path"]
    if path.startswith("/api/"):
        request.scope["path"] = path[4:]
    return await call_next(request)


@app.exception_handler(llm.NoCredentials)
async def _no_credentials(request, exc):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


log = logging.getLogger("dejavu")
store = MemoryStore()
_write_lock = threading.Lock()


# --- payloads ------------------------------------------------------------
class CaptureIn(BaseModel):
    context: str = ""
    error_text: str = ""
    resolution: str = ""
    failed_attempts: list[str] = Field(default_factory=list)


class ProbeIn(BaseModel):
    text: str
    top_k: int = 3
    threshold: float | None = None


class EditIn(BaseModel):
    title: str | None = None
    context: str | None = None
    resolution: str | None = None
    failed_attempts: list[str] | None = None


def _view(m: Memory) -> dict[str, Any]:
    return {
        "id": m.id, "kind": m.kind, "title": m.title, "context": m.context,
        "error_text": m.error_text, "resolution": m.resolution,
        "failed_attempts": m.failed_attempts, "fingerprint": m.fingerprint,
        "reusability": round(m.reusability, 3),
        "confidence": round(relevance.current_confidence(m), 3),
        "stored_confidence": round(m.confidence, 3),
        "hit_count": m.hit_count, "confirm_count": m.confirm_count,
        "reject_count": m.reject_count, "archived": bool(m.archived),
        "parent_id": m.parent_id,
        "age_days": round((time.time() - m.created_at) / 86400, 1),
    }


# The write-through must never fail a capture, but swallowing errors silently
# means a broken integration looks identical to a working one. Outcomes are
# recorded here and surfaced on /health so the state is observable.
_mirror_state: dict[str, Any] = {
    "queued": 0, "failed": 0, "last_job": None, "last_error": None,
}


def _mirror(title: str, error_text: str, resolution: str,
            fingerprint: dict[str, Any]) -> None:
    """Best-effort write-through to Memcode. Never allowed to fail a capture."""
    if not memcode.available():
        return
    try:
        job_id, _ = memcode.ingest(title, error_text, resolution, fingerprint)
        _mirror_state["queued"] += 1
        _mirror_state["last_job"] = job_id
        _mirror_state["last_error"] = None
        log.info("mirrored to memcode: %s", job_id)
    except Exception as exc:                      # noqa: BLE001 - deliberately broad
        _mirror_state["failed"] += 1
        _mirror_state["last_error"] = f"{type(exc).__name__}: {exc}"
        log.warning("memcode mirror failed: %s", _mirror_state["last_error"])


def _debug_only() -> None:
    if not config.DEBUG_ENDPOINTS:
        raise HTTPException(404, "Debug endpoints are disabled (DEJAVU_DEBUG=0).")


# --- endpoints -----------------------------------------------------------
@app.get("/health")
def health() -> dict[str, Any]:
    try:
        provider = llm.active_provider()
    except RuntimeError:          # no credentials: report it, don't crash the health check
        provider = None
    return {
        "ok": True,
        "llm_provider": provider,
        "embedding_backend": embeddings.backend(),
        "memcode": memcode.available(),
        "memcode_mirror": dict(_mirror_state),
        "debug_endpoints": config.DEBUG_ENDPOINTS,
        "memories": len(store.all(include_archived=True)),
        "surface_threshold": config.PROFILES[embeddings.backend()]["surface_threshold"],
    }


@app.post("/memories")
def capture(body: CaptureIn, background: BackgroundTasks) -> dict[str, Any]:
    """Capture a mistake: fingerprint it, triage it, and keep it only if it earns a place."""
    if not (body.error_text.strip() or body.context.strip()):
        raise HTTPException(400, "Give at least an error or some context.")

    fp = extract(context=body.context, error_text=body.error_text,
                 resolution=body.resolution, failed_attempts=body.failed_attempts)

    if fp["reusability"] < config.KEEP_THRESHOLD:
        return {
            "kept": False,
            "fingerprint": fp,
            "reason": fp["reusability_reason"],
            "reusability": fp["reusability"],
        }

    now = time.time()
    with _write_lock:
        mem = store.add(Memory(
            id="", kind="raw", title=fp["title"], context=body.context,
            error_text=body.error_text, resolution=body.resolution,
            failed_attempts=body.failed_attempts, fingerprint=fp,
            embedding=embeddings.embed_memory(fp["title"], body.error_text,
                                              body.resolution, fp),
            reusability=fp["reusability"], confidence=1.0,
            created_at=now, reinforced_at=now))
        patterns = consolidate.run(store)

    background.add_task(_mirror, mem.title, body.error_text, body.resolution, fp)

    return {
        "kept": True,
        "memory": _view(mem),
        "reason": fp["reusability_reason"],
        "consolidated": [_view(p) for p in patterns],
    }


@app.get("/memories")
def list_memories(include_archived: bool = False) -> dict[str, Any]:
    mems = store.all(include_archived=include_archived)
    return {
        "count": len(mems),
        "memories": [_view(m) for m in mems],
    }


@app.patch("/memories/{memory_id}")
def edit(memory_id: str, body: EditIn) -> dict[str, Any]:
    mem = store.get(memory_id)
    if not mem:
        raise HTTPException(404, "No such memory.")
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if fields:
        store.update(memory_id, **fields)
    return {"memory": _view(store.get(memory_id))}


@app.delete("/memories/{memory_id}")
def delete(memory_id: str) -> dict[str, Any]:
    if not store.get(memory_id):
        raise HTTPException(404, "No such memory.")
    store.delete(memory_id)
    return {"deleted": memory_id}


@app.post("/probe")
def probe(body: ProbeIn) -> dict[str, Any]:
    """The ambient hook. Paste a problem; get back what you already know about it."""
    text = body.text.strip()
    if len(text) < 12:
        return {"hits": [], "fingerprint": None, "reason": "too short to fingerprint"}

    fp = probe_fingerprint(text)
    emb = embeddings.embed([text], is_query=True)[0]
    hits = relevance.search(store, fp, emb, top_k=body.top_k, threshold=body.threshold)

    return {
        "fingerprint": fp,
        "threshold": (body.threshold if body.threshold is not None
                      else config.PROFILES[embeddings.backend()]["surface_threshold"]),
        "hits": [h.to_dict() for h in hits],
    }


@app.post("/memories/{memory_id}/confirm")
def confirm(memory_id: str) -> dict[str, Any]:
    mem = store.get(memory_id)
    if not mem:
        raise HTTPException(404, "No such memory.")
    before = relevance.current_confidence(mem)
    after = relevance.confirm(store, mem)
    return {"id": memory_id, "confidence_before": round(before, 3),
            "confidence_after": round(after, 3)}


@app.post("/memories/{memory_id}/reject")
def reject(memory_id: str) -> dict[str, Any]:
    mem = store.get(memory_id)
    if not mem:
        raise HTTPException(404, "No such memory.")
    before = relevance.current_confidence(mem)
    after = relevance.reject(store, mem)
    return {"id": memory_id, "confidence_before": round(before, 3),
            "confidence_after": round(after, 3),
            "archived": after < config.ARCHIVE_FLOOR}


@app.post("/debug/restore", dependencies=[Depends(_debug_only)])
def restore() -> dict[str, Any]:
    """Development utility: undo the effects of fast-forwarding the clock.

    `/debug/advance-time` is one-way — it ages memories and the sweep archives
    whatever falls through the floor. Without this, the only way back is to drop
    the database and re-seed from a terminal, which is a poor place to find
    yourself mid-conversation. Restores full confidence and un-archives.
    """
    now = time.time()
    restored = 0
    for m in store.all(include_archived=True):
        store.update(m.id, confidence=1.0, reinforced_at=now, archived=0)
        restored += 1
    return {"restored": restored,
            "memories": [_view(m) for m in store.all(include_archived=True)]}


@app.post("/debug/advance-time", dependencies=[Depends(_debug_only)])
def advance_time(days: float = 45.0) -> dict[str, Any]:
    """Development utility: age every memory so decay and archiving can be observed."""
    store.shift_time(days)
    archived = relevance.sweep_archive(store)
    return {"advanced_days": days, "archived": archived,
            "memories": [_view(m) for m in store.all(include_archived=True)]}


# --- built interface (present in the Docker image, absent in development) ---
# Mounted last so every API route above wins over the catch-all static handler.
_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
if _DIST.is_dir():
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="web")
