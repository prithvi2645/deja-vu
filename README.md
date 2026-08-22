# Deja Vu

**You've been here before. Now it tells you.**

Deja Vu is a memory layer for the mistakes you've already solved. It captures a bug, its context and its
fix; extracts a *structural fingerprint* of the underlying problem; and then — without being asked —
surfaces the relevant memory the moment you hit something with the same shape.

Built for problem statement #6, *Mistake-Memo AI — Learn From Your Past Mistakes*.

---

## Why not just embed the text and search it?

That's the obvious build, and it breaks in two directions:

- **False negatives.** Two bugs with the same root cause but different wording — a Python `asyncio`
  race and a JS `Promise.all` race — share no surface text, so they never match.
- **False positives.** Two bugs with similar wording but different causes — `connection refused` from
  a wrong port vs. from a dead container — match strongly and wrongly.

Cosine similarity models *text*. Deja Vu models *problem structure*.

## How it works

| Stage | What happens |
|---|---|
| **Dual extraction** | Every capture produces an embedding **and** a structured fingerprint: root-cause category (closed enum), domain, entities, symptom, trigger condition, severity. |
| **Write-time triage** | A reusability score decides what's worth remembering at all. One-off typos are rejected, out loud. |
| **Hybrid retrieval** | `0.45·semantic + 0.25·root-cause + 0.20·entities + 0.10·domain`, gated by confidence. Every hit explains *why* it matched. |
| **Confidence decay** | Memories fade on a 30-day half-life and strengthen when confirmed. Untouched ones auto-archive. |
| **Consolidation** | Three or more memories on the same fingerprint get promoted into one generalized *pattern memory* — the habit underneath the incidents. |
| **Negative memory** | Failed fix attempts are stored too: *"you tried A and B, neither worked; C did."* |
| **Ambient surfacing** | No search box. Paste an error, and the nudge comes to you. |

These map directly onto the problem statement's advanced challenge — *what* is worth remembering,
*when* a memory is relevant, and *how confidently* it should be surfaced.

## Stack

React + Vite · FastAPI · SQLite + numpy · Claude `claude-opus-5` · Voyage AI embeddings

## Running it

```bash
cp .env.example .env      # add your two keys
pip install -r dejavu/requirements.txt
uvicorn dejavu.main:app --reload
```

Build reference and demo script: [BUILD-PLAN.md](BUILD-PLAN.md)
