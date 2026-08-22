"""Memcode Memory API v2 client — the semantic substrate.

Deja Vu uses Memcode for durable storage and semantic recall, and keeps the memory
*policy* in its own code. Memcode answers "what looks similar?"; this project still
decides what was worth keeping, whether the match is structurally real, and how much
confidence to attach to it.

Two API facts shape this client:

- **Ingest is asynchronous.** It returns a job id and a status URL; a memory is not
  immediately searchable. `ingest_and_wait` polls so callers that need
  read-after-write can opt into blocking.
- **`metadata` is returned but is not a documented ingest input.** The fingerprint is
  therefore folded into the ingested text itself, so it survives the round trip and can
  be recovered from search results.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any

import httpx

BASE = os.getenv("MEMCODE_MEMORY_URL", "https://memory.memcode.in").rstrip("/")
_FP_MARKER = "[deja-vu-fingerprint]"


class MemcodeError(RuntimeError):
    pass


def available() -> bool:
    return bool(os.getenv("MEMCODE_MEMORY_KEY"))


def _headers() -> dict[str, str]:
    key = os.getenv("MEMCODE_MEMORY_KEY")
    if not key:
        raise MemcodeError("MEMCODE_MEMORY_KEY is not set in .env")
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def _unwrap(resp: httpx.Response) -> dict[str, Any]:
    if resp.status_code == 402:
        raise MemcodeError("Memcode: insufficient credits (402).")
    if resp.status_code == 401:
        raise MemcodeError("Memcode: unauthorized - check MEMCODE_MEMORY_KEY (mc_live_...).")
    resp.raise_for_status()
    body = resp.json()
    if body.get("status") != "ok":
        raise MemcodeError(f"Memcode error: {body.get('error')}")
    return body.get("data") or {}


def _compose(title: str, error_text: str, resolution: str,
             fingerprint: dict[str, Any]) -> str:
    """Fold the fingerprint into the ingested text so it survives the round trip."""
    return (
        f"{title}\n\n"
        f"Error: {error_text}\n"
        f"Resolution: {resolution}\n"
        f"{_FP_MARKER} {json.dumps(fingerprint, separators=(',', ':'))}"
    )


def parse_fingerprint(content: str) -> dict[str, Any] | None:
    """Recover a fingerprint from stored content, if one was folded in."""
    if _FP_MARKER not in content:
        return None
    try:
        return json.loads(content.split(_FP_MARKER, 1)[1].strip())
    except (ValueError, IndexError):
        return None


def ingest(title: str, error_text: str, resolution: str,
           fingerprint: dict[str, Any], *, effort: str = "low") -> tuple[str, str]:
    """Queue a memory for ingestion. Returns (job_id, status_url)."""
    data = _unwrap(httpx.post(
        f"{BASE}/v2/memory/ingest",
        headers=_headers(),
        json={
            "user_query": _compose(title, error_text, resolution, fingerprint),
            "agent_response": resolution or "Recorded.",
            "effort_level": effort,
        },
        timeout=45.0,
    ))
    return data["job_id"], data.get("status_url") or ""


def ingest_and_wait(title: str, error_text: str, resolution: str,
                    fingerprint: dict[str, Any], *,
                    timeout_s: float = 25.0, poll_s: float = 1.5) -> tuple[str, bool]:
    """Ingest and block until the job leaves the queue.

    Returns (job_id, settled). `settled=False` means the job is still processing —
    the capture is accepted but not yet searchable, which matters for any
    caller that writes then immediately reads.
    """
    job_id, status_url = ingest(title, error_text, resolution, fingerprint)
    if status_url and status_url.startswith("/"):
        status_url = BASE + status_url
    if not status_url:
        return job_id, False
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        time.sleep(poll_s)
        try:
            r = httpx.get(status_url, headers=_headers(), timeout=20.0)
            if r.status_code == 200:
                state = str((r.json().get("data") or {}).get("status", "")).lower()
                if state in ("done", "completed", "succeeded", "ok", "finished"):
                    return job_id, True
                if state in ("failed", "error"):
                    raise MemcodeError(f"Memcode ingest job {job_id} failed.")
        except httpx.HTTPError:
            pass          # transient; keep polling until the deadline
    return job_id, False


def search(query: str, *, top_k: int = 10,
           minimum_score: float = 0.0) -> list[dict[str, Any]]:
    """Semantic search. Returns [{content, score, domain, fingerprint}]."""
    data = _unwrap(httpx.post(
        f"{BASE}/v2/memory/search",
        headers=_headers(),
        json={"query": query, "top_k": top_k, "minimum_score": minimum_score,
              "include_original_chunks": False},
        timeout=45.0,
    ))
    # The live API returns everything under data.results; the published docs
    # still describe memory_results/original_chunks. Read results first and fall
    # back, so this keeps working whichever shape the server sends.
    rows = data.get("results")
    if not rows:
        rows = (data.get("memory_results") or []) + (data.get("original_chunks") or [])

    out: list[dict[str, Any]] = []
    for r in rows:
        content = r.get("content", "")
        meta = r.get("metadata") or {}
        out.append({
            "content": content,
            "score": float(r.get("score", 0.0)),
            "domain": r.get("domain", ""),
            "memcode_id": meta.get("memory_id") or meta.get("id"),
            "fingerprint": parse_fingerprint(content),
        })
    out.sort(key=lambda h: h["score"], reverse=True)
    return out


def list_memories(limit: int = 100) -> list[dict[str, Any]]:
    data = _unwrap(httpx.get(f"{BASE}/v2/memory", headers=_headers(),
                             params={"limit": limit}, timeout=30.0))
    return data.get("items", [])
