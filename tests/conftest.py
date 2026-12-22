"""Offline test harness: no API keys, no network, a throwaway database.

The LLM is replaced by a deterministic keyword classifier so the *engine* (retrieval,
decay, consolidation, the HTTP layer) is what is under test, not model behaviour.
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Must happen before dejavu is imported: config reads the environment at import time.
_tmp = tempfile.mkdtemp(prefix="dejavu-test-")
os.environ["DEJAVU_DB"] = str(Path(_tmp) / "test.db")
for k in ("ANTHROPIC_API_KEY", "MEMCODE_API_KEY", "VOYAGE_API_KEY", "MEMCODE_MEMORY_KEY"):
    os.environ[k] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from dejavu import config, consolidate, main  # noqa: E402

_CAUSES = [
    ("async-lifecycle", ("gather", "promise.all", "clientsession", "session is closed",
                         "after shutdown", "event loop", "cancelled")),
    ("config-drift", ("connection refused", "wrong port", "env var", "502")),
    ("null-undefined-handling", ("nonetype", "undefined is not", "null pointer")),
    ("type-coercion", ("'1' + 1", "implicit conversion", "coerc")),
]
_DOMAINS = [("python", ("python", "asyncio", "aiohttp", "nonetype")),
            ("javascript", ("javascript", "promise", "node", "undefined is not")),
            ("go", ("goroutine", "golang", "context canceled"))]
_ENTITIES = ["aiohttp", "asyncio", "gather", "promise.all", "clientsession", "socket",
             "docker", "nginx", "goroutine", "redis"]


def fake_fingerprint(text: str) -> dict:
    t = text.lower()
    cause = next((c for c, keys in _CAUSES if any(k in t for k in keys)), "other")
    domain = next((d for d, keys in _DOMAINS if any(k in t for k in keys)), "other")
    typo = "typo" in t
    return {
        "title": (text.strip().splitlines() or ["untitled"])[0][:60],
        "domain": domain, "root_cause_category": cause,
        "entities": [e for e in _ENTITIES if e in t][:6],
        "symptom": text.strip()[:80], "trigger_condition": f"when {cause} conditions recur",
        "severity": 3, "generality": "one-off" if typo else "recurring",
        "reusability": 0.1 if typo else 0.8,
        "reusability_reason": "a typo teaches nothing" if typo else "likely to recur",
    }


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    """Every test starts from an empty store, on the offline lexical backend."""
    monkeypatch.setattr(config, "VOYAGE_API_KEY", "")
    monkeypatch.setattr(main, "extract",
                        lambda *, context, error_text, resolution="", failed_attempts=None:
                        fake_fingerprint(f"{context}\n{error_text}\n{resolution}"))
    monkeypatch.setattr(main, "probe_fingerprint", fake_fingerprint)
    monkeypatch.setattr(consolidate.llm, "structured",
                        lambda system, user, schema: {"title": "Using things after teardown",
                                                      "lesson": "Keep the owner alive until the work finishes."})
    monkeypatch.setattr(main, "_mirror", lambda *a, **k: None)
    main.store.conn.execute("DELETE FROM memories")
    main.store.conn.commit()
    yield


@pytest.fixture
def client():
    return TestClient(main.app)


@pytest.fixture
def seed(client):
    """Capture helper returning the stored memory dict."""
    def _seed(error, fix="fixed it", context=""):
        r = client.post("/memories", json={"error_text": error, "resolution": fix, "context": context})
        assert r.status_code == 200, r.text
        return r.json()
    return _seed
