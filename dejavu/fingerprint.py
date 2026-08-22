"""Dual extraction: the structural fingerprint that sits alongside the embedding.

This is the piece that separates Deja from text search. One Claude call at write
time turns free-form prose into a structured description of the *problem shape*,
and scores how reusable the lesson is. Retrieval then blends structure with
semantics instead of relying on wording alone.

The root-cause vocabulary is enforced by the API via a JSON-schema `enum`, not by
asking nicely in the prompt. If the model were free to invent categories, every
memory would land in its own bucket and structural matching would quietly stop
working.
"""
from __future__ import annotations

import json
from typing import Any

import anthropic

from . import config

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY or None)
    return _client


FINGERPRINT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {
            "type": "string",
            "description": "Short imperative summary of the mistake, under 70 characters.",
        },
        "domain": {"type": "string", "enum": config.DOMAINS},
        "root_cause_category": {
            "type": "string",
            "enum": config.ROOT_CAUSES,
            "description": "The underlying class of error, NOT the surface symptom. "
                           "Two bugs in different languages can share a category.",
        },
        "entities": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Concrete named things involved: libraries, functions, config "
                           "keys, env vars. Lowercase. At most 6.",
        },
        "symptom": {
            "type": "string",
            "description": "The observable failure, as the developer first saw it.",
        },
        "trigger_condition": {
            "type": "string",
            "description": "The precondition under which this recurs — the sentence that "
                           "would let someone recognise it in a different codebase.",
        },
        "severity": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
        "generality": {
            "type": "string",
            "enum": config.GENERALITY,
            "description": "one-off: typo or environment fluke, teaches nothing. "
                           "recurring: likely to happen again in this stack. "
                           "structural: reflects a real misunderstanding worth remembering.",
        },
        "reusability": {
            "type": "number",
            "description": "0.0-1.0. How much value does remembering this carry the NEXT "
                           "time something similar happens? Typos and one-line slips score "
                           "below 0.2. Structural misunderstandings score above 0.7.",
        },
        "reusability_reason": {
            "type": "string",
            "description": "One short sentence justifying the reusability score, shown to "
                           "the user when a memory is rejected.",
        },
    },
    "required": ["title", "domain", "root_cause_category", "entities", "symptom",
                 "trigger_condition", "severity", "generality", "reusability",
                 "reusability_reason"],
    "additionalProperties": False,
}

_SYSTEM = """You extract structural fingerprints of software mistakes for a memory system.

Your job is to describe the SHAPE of the problem, not its wording. Two bugs that share a
root cause must receive the same root_cause_category even when they occur in different
languages, libraries, and phrasings. Two bugs that merely sound alike must not.

Be strict about reusability. A memory system that remembers everything is a system that
surfaces noise. Typos, one-line slips, and environment flukes are not worth remembering;
say so plainly in reusability_reason."""


def extract(*, context: str, error_text: str, resolution: str = "",
            failed_attempts: list[str] | None = None) -> dict[str, Any]:
    """Extract a fingerprint from a capture. Returns the parsed schema object."""
    parts = []
    if context:
        parts.append(f"<context>\n{context}\n</context>")
    if error_text:
        parts.append(f"<error>\n{error_text}\n</error>")
    if resolution:
        parts.append(f"<resolution>\n{resolution}\n</resolution>")
    if failed_attempts:
        joined = "\n".join(f"- {a}" for a in failed_attempts)
        parts.append(f"<failed_attempts>\n{joined}\n</failed_attempts>")

    response = _get_client().messages.create(
        model=config.MODEL,
        max_tokens=8000,
        system=_SYSTEM,
        output_config={
            "effort": "low",
            "format": {"type": "json_schema", "schema": FINGERPRINT_SCHEMA},
        },
        messages=[{"role": "user", "content": "\n\n".join(parts)}],
    )

    if response.stop_reason == "refusal":
        raise RuntimeError("Fingerprint extraction refused by safety classifier.")

    text = next(b.text for b in response.content if b.type == "text")
    data = json.loads(text)

    # Structured outputs cannot express numeric bounds, so clamp here.
    data["reusability"] = max(0.0, min(1.0, float(data["reusability"])))
    data["entities"] = [e.strip().lower() for e in data["entities"] if e.strip()][:6]
    return data


def probe_fingerprint(text: str) -> dict[str, Any]:
    """Fingerprint an incoming problem the user has not solved yet.

    Same schema, but resolution and reusability are meaningless here — only the
    structural fields feed retrieval.
    """
    return extract(context="", error_text=text)
