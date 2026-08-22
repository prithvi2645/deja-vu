"""Embeddings via Voyage AI.

Anthropic ships no embeddings endpoint and points to Voyage as the partner, so this
is the one external dependency besides Claude. It is deliberately a single function
so the provider can be swapped (Gemini, OpenAI, a local model) without touching
anything else.
"""
from __future__ import annotations

import hashlib
import logging

import httpx
import numpy as np

from . import config

log = logging.getLogger(__name__)
_VOYAGE_URL = "https://api.voyageai.com/v1/embeddings"


def _stub(texts: list[str]) -> np.ndarray:
    """Deterministic pseudo-embeddings so the pipeline runs without a key.

    Structurally valid, semantically meaningless: it lets you exercise storage,
    scoring plumbing and the UI offline, but cosine distances carry no meaning.
    Never demo on this.
    """
    log.warning("VOYAGE_API_KEY unset - using STUB embeddings. Similarity is meaningless.")
    out = np.empty((len(texts), config.EMBED_DIM), dtype=np.float32)
    for i, t in enumerate(texts):
        seed = int.from_bytes(hashlib.sha256(t.encode()).digest()[:8], "big")
        out[i] = np.random.default_rng(seed).standard_normal(config.EMBED_DIM)
    return out / np.linalg.norm(out, axis=1, keepdims=True)


def embed(texts: list[str], *, is_query: bool = False) -> np.ndarray:
    """Return L2-normalised float32 embeddings, shape (len(texts), EMBED_DIM)."""
    if not texts:
        return np.empty((0, config.EMBED_DIM), dtype=np.float32)
    if not config.VOYAGE_API_KEY:
        return _stub(texts)

    resp = httpx.post(
        _VOYAGE_URL,
        headers={"Authorization": f"Bearer {config.VOYAGE_API_KEY}"},
        json={
            "input": texts,
            "model": config.EMBED_MODEL,
            "input_type": "query" if is_query else "document",
        },
        timeout=30.0,
    )
    resp.raise_for_status()
    rows = sorted(resp.json()["data"], key=lambda d: d["index"])
    vecs = np.array([r["embedding"] for r in rows], dtype=np.float32)
    return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity of two already-normalised vectors, clamped to 0..1."""
    return float(np.clip(np.dot(a, b), 0.0, 1.0))
