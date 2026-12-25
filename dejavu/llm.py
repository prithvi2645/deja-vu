"""Provider-agnostic LLM layer for fingerprint extraction and consolidation.

Two backends, same contract:

- **anthropic** — Claude `claude-opus-5` with `output_config.format`.
- **memcode**  — the Memcode router (OpenAI-compatible `/v1/chat/completions`),
  using `response_format: json_schema`. Verified working on `gpt-4.1-mini`.

Provider is chosen by `LLM_PROVIDER`, defaulting to whichever key is present.
The schema is identical either way, so the rest of the system never learns which
model produced a fingerprint.
"""
from __future__ import annotations

import json
import os
from typing import Any

import httpx

from . import config


class NoCredentials(RuntimeError):
    """No LLM key is configured."""


def active_provider() -> str:
    explicit = os.getenv("LLM_PROVIDER", "").strip().lower()
    if explicit in ("anthropic", "memcode"):
        return explicit
    if config.ANTHROPIC_API_KEY:
        return "anthropic"
    if os.getenv("MEMCODE_API_KEY"):
        return "memcode"
    raise NoCredentials(
        "No LLM credentials found. Set ANTHROPIC_API_KEY or MEMCODE_API_KEY in .env"
    )


# --- Anthropic ------------------------------------------------------------
_anthropic_client = None


def _call_anthropic(system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
    global _anthropic_client
    if _anthropic_client is None:
        import anthropic
        _anthropic_client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)

    resp = _anthropic_client.messages.create(
        model=config.MODEL,
        max_tokens=8000,
        temperature=0,
        system=system,
        output_config={"effort": "low",
                       "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": user}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("Extraction refused by safety classifier.")
    return json.loads(next(b.text for b in resp.content if b.type == "text"))


# --- Memcode router (OpenAI-compatible) -----------------------------------
def _call_memcode(system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
    base = os.getenv("MEMCODE_BASE_URL", "https://api.memcode.in/v1").rstrip("/")
    resp = httpx.post(
        f"{base}/chat/completions",
        headers={"Authorization": f"Bearer {os.environ['MEMCODE_API_KEY']}",
                 "Content-Type": "application/json"},
        json={
            "model": os.getenv("MEMCODE_MODEL", "gpt-4.1-mini"),
            "temperature": 0,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "fingerprint", "strict": True,
                                "schema": schema},
            },
        },
        timeout=90.0,
    )
    if resp.status_code == 402:
        raise RuntimeError("Memcode router: insufficient credits.")
    resp.raise_for_status()
    return json.loads(resp.json()["choices"][0]["message"]["content"])


def structured(system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
    """Run a schema-constrained completion on whichever provider is configured."""
    provider = active_provider()
    if provider == "anthropic":
        return _call_anthropic(system, user, schema)
    return _call_memcode(system, user, schema)


def text(system: str, user: str, max_tokens: int = 1200) -> str:
    """Plain-text completion, used by consolidation."""
    provider = active_provider()
    if provider == "anthropic":
        global _anthropic_client
        if _anthropic_client is None:
            import anthropic
            _anthropic_client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        resp = _anthropic_client.messages.create(
            model=config.MODEL, max_tokens=max_tokens, system=system,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": user}])
        return "".join(b.text for b in resp.content if b.type == "text")

    base = os.getenv("MEMCODE_BASE_URL", "https://api.memcode.in/v1").rstrip("/")
    resp = httpx.post(
        f"{base}/chat/completions",
        headers={"Authorization": f"Bearer {os.environ['MEMCODE_API_KEY']}"},
        json={"model": os.getenv("MEMCODE_MODEL", "gpt-4.1-mini"),
              "messages": [{"role": "system", "content": system},
                           {"role": "user", "content": user}]},
        timeout=90.0)
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]
