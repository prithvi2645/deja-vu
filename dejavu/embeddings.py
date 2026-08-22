"""Vector representation of a memory.

Two backends behind one function, chosen by whether a key is present:

- **Voyage AI** when `VOYAGE_API_KEY` is set. Anthropic ships no embeddings
  endpoint and points to Voyage, so that is the hosted path.
- **A local hashing vectorizer otherwise.** Not a neural embedding — a normalised,
  sublinear term-frequency vector over hashed tokens, which makes cosine a genuine
  lexical similarity. It costs nothing, adds no latency, works with the network
  off, and is honest about what it is.

The local path is deliberately good enough to ship. In this system the semantic
term carries only 0.45 of the score, and the structural terms — root cause,
entities, domain — do the discriminating work. A lexical vector is a fair
stand-in for "how similarly is this worded", which is exactly the job that term
has.
"""
from __future__ import annotations

import hashlib
import math
import re

import httpx
import numpy as np

from . import config

_VOYAGE_URL = "https://api.voyageai.com/v1/embeddings"

# Split on non-alphanumerics, and also break camelCase and dotted.paths apart so
# `ClientSession` and `asyncio.gather` contribute their parts.
_SPLIT = re.compile(r"[^A-Za-z0-9]+")
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def _tokens(text: str) -> list[str]:
    out: list[str] = []
    for raw in _SPLIT.split(text):
        if not raw:
            continue
        for part in _CAMEL.split(raw):
            p = part.lower()
            if len(p) >= 2:
                out.append(p)
    return out


def _bucket(token: str, dim: int) -> int:
    return int.from_bytes(hashlib.blake2b(token.encode(), digest_size=8).digest(),
                          "big") % dim


def lexical(texts: list[str], dim: int = config.EMBED_DIM) -> np.ndarray:
    """Hashed, sublinear-TF, L2-normalised bag of words."""
    out = np.zeros((len(texts), dim), dtype=np.float32)
    for i, text in enumerate(texts):
        counts: dict[int, int] = {}
        for tok in _tokens(text):
            b = _bucket(tok, dim)
            counts[b] = counts.get(b, 0) + 1
        for b, c in counts.items():
            out[i, b] = 1.0 + math.log(c)          # sublinear tf damps repetition
        norm = np.linalg.norm(out[i])
        if norm > 0:
            out[i] /= norm
    return out


def _voyage(texts: list[str], is_query: bool) -> np.ndarray:
    resp = httpx.post(
        _VOYAGE_URL,
        headers={"Authorization": f"Bearer {config.VOYAGE_API_KEY}"},
        json={"input": texts, "model": config.EMBED_MODEL,
              "input_type": "query" if is_query else "document"},
        timeout=30.0,
    )
    resp.raise_for_status()
    rows = sorted(resp.json()["data"], key=lambda d: d["index"])
    vecs = np.array([r["embedding"] for r in rows], dtype=np.float32)
    return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)


def backend() -> str:
    return "voyage" if config.VOYAGE_API_KEY else "lexical"


def embed(texts: list[str], *, is_query: bool = False) -> np.ndarray:
    """L2-normalised float32 vectors, shape (len(texts), EMBED_DIM)."""
    if not texts:
        return np.empty((0, config.EMBED_DIM), dtype=np.float32)
    if config.VOYAGE_API_KEY:
        return _voyage(texts, is_query)
    return lexical(texts)


def embed_memory(title: str, error_text: str, resolution: str,
                 fingerprint: dict) -> np.ndarray:
    """Compose the text a memory is embedded from.

    Symptom and trigger condition are included because they describe the problem
    rather than the incident, which is what a future query will look like.
    """
    fp = fingerprint or {}
    blob = " ".join(filter(None, [
        title, error_text, resolution,
        fp.get("symptom", ""), fp.get("trigger_condition", ""),
        " ".join(fp.get("entities", [])),
    ]))
    return embed([blob])[0]


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.clip(np.dot(a, b), 0.0, 1.0))
