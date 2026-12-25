"""HTTP-level behaviour of the engine, with a deterministic stand-in for the LLM."""
from dejavu import config, llm, main

PY_ASYNC = "python asyncio gather: aiohttp ClientSession is closed after shutdown"
JS_ASYNC = "javascript Promise.all rejects after the socket is closed at shutdown"


def test_health_reports_backend_and_debug_flag(client):
    h = client.get("/health").json()
    assert h["ok"] and h["embedding_backend"] == "lexical"
    assert h["debug_endpoints"] is True


def test_capture_needs_some_content(client):
    assert client.post("/memories", json={}).status_code == 400


def test_one_off_typo_is_refused_with_a_reason(client):
    r = client.post("/memories", json={"error_text": "typo in a variable name"}).json()
    assert r["kept"] is False
    assert r["reason"] and client.get("/memories").json()["count"] == 0


def test_capture_list_edit_delete_roundtrip(client, seed):
    mem = seed(PY_ASYNC)["memory"]
    assert client.get("/memories").json()["count"] == 1
    r = client.patch(f"/memories/{mem['id']}", json={"title": "Renamed"})
    assert r.json()["memory"]["title"] == "Renamed"
    assert client.delete(f"/memories/{mem['id']}").json()["deleted"] == mem["id"]
    assert client.delete(f"/memories/{mem['id']}").status_code == 404
    assert client.patch(f"/memories/{mem['id']}", json={"title": "x"}).status_code == 404


def test_missing_llm_key_is_explained(client, monkeypatch):
    def no_key(*args, **kwargs):
        raise llm.NoCredentials("No LLM credentials found.")
    monkeypatch.setattr(main, "extract", no_key)
    monkeypatch.setattr(main, "probe_fingerprint", no_key)
    for r in (client.post("/memories", json={"error_text": PY_ASYNC}), client.post("/probe", json={"text": PY_ASYNC})):
        assert r.status_code == 503 and "credentials" in r.json()["detail"]


def test_probe_ignores_text_too_short_to_fingerprint(client):
    assert client.post("/probe", json={"text": "oops"}).json()["hits"] == []


def test_cross_language_probe_matches_on_root_cause_not_wording(client, seed):
    seed(PY_ASYNC)
    seed("connection refused because the wrong port was configured for nginx in docker")
    hits = client.post("/probe", json={"text": JS_ASYNC}).json()["hits"]
    assert hits, "a same-root-cause memory in another language should surface"
    assert hits[0]["fingerprint"]["root_cause_category"] == "async-lifecycle"
    assert any("same root cause" in r for r in hits[0]["reasons"])
    assert all(h["fingerprint"]["root_cause_category"] != "config-drift" for h in hits)


def test_unrelated_probe_surfaces_nothing(client, seed):
    seed(PY_ASYNC)
    r = client.post("/probe", json={"text": "how do I centre a div with flexbox in css layout"}).json()
    assert r["hits"] == []


def test_confirm_strengthens_and_reject_weakens(client, seed):
    mid = seed(PY_ASYNC)["memory"]["id"]
    down = client.post(f"/memories/{mid}/reject").json()
    assert down["confidence_after"] < down["confidence_before"]
    up = client.post(f"/memories/{mid}/confirm").json()
    assert up["confidence_after"] > up["confidence_before"]
    assert client.post("/memories/nope/confirm").status_code == 404


def test_repeated_rejection_archives_a_memory(client, seed):
    mid = seed(PY_ASYNC)["memory"]["id"]
    archived = False
    for _ in range(6):
        archived = client.post(f"/memories/{mid}/reject").json()["archived"]
        if archived:
            break
    assert archived
    assert client.get("/memories").json()["count"] == 0
    assert client.get("/memories?include_archived=true").json()["count"] == 1


def test_three_incidents_with_one_root_cause_become_a_pattern(client, seed):
    seed(PY_ASYNC)
    seed(JS_ASYNC)
    last = seed("go goroutine uses a context after shutdown: context canceled event loop")
    patterns = last["consolidated"]
    assert len(patterns) == 1 and patterns[0]["kind"] == "pattern"
    raw = [m for m in client.get("/memories").json()["memories"] if m["kind"] == "raw"]
    assert raw and all(m["parent_id"] == patterns[0]["id"] for m in raw)


def test_time_machine_ages_memories_and_restore_undoes_it(client, seed):
    seed(PY_ASYNC)
    aged = client.post("/debug/advance-time", params={"days": 120}).json()
    assert aged["memories"][0]["confidence"] < 0.2
    restored = client.post("/debug/restore").json()
    assert restored["restored"] == 1
    assert client.get("/memories").json()["memories"][0]["confidence"] == 1.0


def test_debug_endpoints_can_be_switched_off(client, monkeypatch):
    monkeypatch.setattr(config, "DEBUG_ENDPOINTS", False)
    assert client.post("/debug/restore").status_code == 404
    assert client.post("/debug/advance-time").status_code == 404
    assert client.get("/health").json()["debug_endpoints"] is False


def test_api_prefix_is_accepted_so_one_process_can_serve_the_ui(client):
    assert client.get("/api/health").json()["ok"] is True
    assert client.get("/api/memories").json()["count"] == 0
