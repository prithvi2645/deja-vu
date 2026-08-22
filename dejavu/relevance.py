"""Hybrid retrieval and confidence dynamics.

This module is the project. Everything else is plumbing around two ideas:

1. Relevance blends *structural* match (root cause, entities, domain) with
   *semantic* match (embedding cosine). Cosine alone produces false negatives on
   same-cause-different-wording and false positives on different-cause-similar-
   wording; the structural terms fix both directions.

2. Every score is damped by a confidence that decays on a 30-day half-life and
   recovers when the user confirms a memory helped. A memory that has not proved
   itself in months cannot shout over one that has - but it is not silenced
   either, because an old memory that matches perfectly is still the right answer.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any

import numpy as np

from . import config
from .embeddings import backend, cosine
from .store import Memory, MemoryStore

_LAMBDA = math.log(2) / config.HALF_LIFE_DAYS


# --- confidence ----------------------------------------------------------
def current_confidence(mem: Memory, now: float | None = None) -> float:
    """Stored confidence decayed by time since it was last reinforced."""
    days = ((now or time.time()) - mem.reinforced_at) / 86400.0
    decayed = mem.confidence * math.exp(-_LAMBDA * max(0.0, days))
    return max(config.CONFIDENCE_MIN, min(1.0, decayed))


def confirm(store: MemoryStore, mem: Memory) -> float:
    """User says this helped: bank the decayed value, boost, reset the clock."""
    new = min(1.0, current_confidence(mem) + config.CONFIRM_BOOST)
    store.update(mem.id, confidence=new, reinforced_at=time.time(),
                 confirm_count=mem.confirm_count + 1, archived=0)
    return new


def reject(store: MemoryStore, mem: Memory) -> float:
    """User says this was noise: weaken it, archive if it falls through the floor."""
    new = max(config.CONFIDENCE_MIN, current_confidence(mem) - config.REJECT_PENALTY)
    archived = 1 if new < config.ARCHIVE_FLOOR else mem.archived
    store.update(mem.id, confidence=new, reject_count=mem.reject_count + 1,
                 archived=archived)
    return new


def sweep_archive(store: MemoryStore) -> list[str]:
    """Archive anything decayed below the floor without being reinforced.

    The visible answer to "decides what is worth remembering" over time, as
    opposed to at write time.
    """
    archived: list[str] = []
    for m in store.all():
        if m.kind == "pattern":
            continue                      # consolidated lessons are not left to rot
        if current_confidence(m) < config.ARCHIVE_FLOOR:
            store.update(m.id, archived=1)
            archived.append(m.id)
    return archived


# --- structural similarity ----------------------------------------------
def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


@dataclass
class Hit:
    memory: Memory
    score: float
    confidence: float
    semantic: float
    reasons: list[str]

    def to_dict(self) -> dict[str, Any]:
        m = self.memory
        return {
            "id": m.id, "kind": m.kind, "title": m.title,
            "resolution": m.resolution, "failed_attempts": m.failed_attempts,
            "fingerprint": m.fingerprint,
            "score": round(self.score, 3),
            "confidence": round(self.confidence, 3),
            "semantic": round(self.semantic, 3),
            "reasons": self.reasons,
        }


def relevance(query_fp: dict[str, Any], query_emb: np.ndarray,
              mem: Memory, now: float | None = None) -> Hit:
    """Score one memory against an incoming problem, with an explanation."""
    reasons: list[str] = []

    sem = cosine(query_emb, mem.embedding)

    m_fp = mem.fingerprint
    same_cause = m_fp.get("root_cause_category") == query_fp.get("root_cause_category")
    if same_cause:
        reasons.append("same root cause: " + str(m_fp.get("root_cause_category")))

    q_ents = {e.lower() for e in query_fp.get("entities", [])}
    m_ents = {e.lower() for e in m_fp.get("entities", [])}
    ent_score = jaccard(q_ents, m_ents)
    shared = q_ents & m_ents
    if shared:
        reasons.append("shared: " + ", ".join(sorted(shared)[:3]))

    same_domain = m_fp.get("domain") == query_fp.get("domain")
    if same_domain and not same_cause:
        reasons.append("same domain: " + str(m_fp.get("domain")))

    w = config.PROFILES[backend()]
    base = (w["semantic"] * sem
            + w["root_cause"] * (1.0 if same_cause else 0.0)
            + w["entities"] * ent_score
            + w["domain"] * (1.0 if same_domain else 0.0))

    conf = current_confidence(mem, now)
    if sem >= 0.75 and not reasons:
        reasons.append("closely worded")

    # Confidence dampens rather than annihilates - see CONFIDENCE_WEIGHT_FLOOR.
    floor = config.CONFIDENCE_WEIGHT_FLOOR
    damped = floor + (1.0 - floor) * conf

    return Hit(memory=mem, score=base * damped, confidence=conf,
               semantic=sem, reasons=reasons)


def search(store: MemoryStore, query_fp: dict[str, Any], query_emb: np.ndarray,
           *, top_k: int = 3, threshold: float | None = None) -> list[Hit]:
    """Rank active memories against an incoming problem.

    A pattern memory suppresses its own children so the user sees one generalized
    lesson rather than four near-duplicate incidents.
    """
    thr = (config.PROFILES[backend()]["surface_threshold"]
           if threshold is None else threshold)
    hits = [relevance(query_fp, query_emb, m) for m in store.all()]
    hits = [h for h in hits if h.score >= thr]
    hits.sort(key=lambda h: h.score, reverse=True)

    surfaced_patterns = {h.memory.id for h in hits if h.memory.kind == "pattern"}
    hits = [h for h in hits if h.memory.parent_id not in surfaced_patterns]

    for h in hits[:top_k]:
        store.update(h.memory.id, hit_count=h.memory.hit_count + 1)
    return hits[:top_k]
