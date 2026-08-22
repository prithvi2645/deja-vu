"""Memory abstraction: promoting repeated incidents into one generalized lesson.

Nothing in the problem statement's core feature list does this, which is exactly
why it is here. Storing four near-identical async bugs and surfacing all four is
memory *storage*. Noticing that they are the same habit and saying so once is
memory *abstraction*.
"""
from __future__ import annotations

import time
from typing import Any

import numpy as np

from . import config, llm
from .embeddings import backend, cosine, embed_memory
from .store import Memory, MemoryStore

_SYSTEM = """You write generalized lessons from repeated software mistakes.

You are given several incidents that share a root cause. Write the lesson underneath
them: the habit or misunderstanding that keeps producing this class of bug, and the
durable rule that prevents it. Address the developer as "you".

Be concrete and short. Do not list the incidents back; the reader has already seen
them. Do not hedge."""

_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string",
                  "description": "The pattern, under 70 chars. Name the habit, not the error."},
        "lesson": {"type": "string",
                   "description": "2-3 sentences: what you keep doing, and the rule that fixes it."},
    },
    "required": ["title", "lesson"],
    "additionalProperties": False,
}


def find_clusters(store: MemoryStore) -> list[list[Memory]]:
    """Groups of raw memories sharing a fingerprint and sitting close in vector space."""
    # Group by root cause ALONE, not by (root cause, domain). Three
    # async-lifecycle bugs in Python, JavaScript and Go are the same habit wearing
    # three different syntaxes - splitting them by language would hide exactly the
    # pattern this system exists to find.
    groups: dict[str, list[Memory]] = {}
    for m in store.active_raw():
        key = m.fingerprint.get("root_cause_category", "other")
        if key == "other":
            continue                      # a catch-all bucket is not a pattern
        groups.setdefault(key, []).append(m)

    out: list[list[Memory]] = []
    for members in groups.values():
        if len(members) < config.CLUSTER_MIN_SIZE:
            continue
        # Cohesion is checked against the active profile: a lexical vector scores a
        # cross-language pair near zero, so a threshold tuned for neural embeddings
        # would make cross-language consolidation impossible.
        floor = config.PROFILES[backend()]["cluster_cohesion"]
        sims = [cosine(a.embedding, b.embedding)
                for i, a in enumerate(members) for b in members[i + 1:]]
        if sims and float(np.mean(sims)) >= floor:
            out.append(members)
    return out


def promote(store: MemoryStore, members: list[Memory]) -> Memory:
    """Write one pattern memory and mark its incidents as absorbed."""
    incidents = "\n\n".join(
        f"Incident {i + 1}: {m.title}\n  error: {m.error_text}\n  fix: {m.resolution}"
        for i, m in enumerate(members))

    result = llm.structured(_SYSTEM, incidents, _SCHEMA)

    first = members[0].fingerprint
    entities = sorted({e for m in members for e in m.fingerprint.get("entities", [])})[:6]
    domains = {m.fingerprint.get("domain", "other") for m in members}
    fingerprint: dict[str, Any] = {
        "domain": first.get("domain", "other") if len(domains) == 1 else "multi",
        "root_cause_category": first.get("root_cause_category", "other"),
        "entities": entities,
        "symptom": f"recurring {first.get('root_cause_category', 'issue')}",
        "trigger_condition": result["lesson"],
        "severity": max(m.fingerprint.get("severity", 3) for m in members),
        "generality": "structural",
        "reusability": 1.0,
        "reusability_reason": f"Consolidated from {len(members)} incidents.",
    }

    now = time.time()
    pattern = store.add(Memory(
        id="", kind="pattern", title=result["title"], context="",
        error_text=f"Seen {len(members)} times.", resolution=result["lesson"],
        failed_attempts=[], fingerprint=fingerprint,
        embedding=embed_memory(result["title"], "", result["lesson"], fingerprint),
        reusability=1.0, confidence=1.0, created_at=now, reinforced_at=now))

    for m in members:
        store.update(m.id, parent_id=pattern.id)
    return pattern


def run(store: MemoryStore) -> list[Memory]:
    """Find every eligible cluster and promote it. Safe to call after each capture."""
    return [promote(store, members) for members in find_clusters(store)]
