# Deja Vu

**You've been here before. Now it tells you.**

Deja Vu is a memory layer for the mistakes you have already solved. It captures a bug, its context
and its fix; extracts a *structural fingerprint* of the underlying problem; and then — without being
asked — surfaces the relevant memory the moment you hit something with the same shape.

Built for **DevCrest Buildathon '26**, problem statement 6: *Mistake-Memo AI — Learn From Your Past
Mistakes*.

---

## The problem with the obvious build

The natural approach is: embed the mistake text, run cosine similarity, show the top matches. It
demos fine and it breaks in two directions.

**False negatives.** Two bugs with the same root cause but different wording — a Python `asyncio`
race and a JavaScript `Promise.all` race — share almost no surface text, so they never match.

**False positives.** Two bugs with similar wording but different causes — `connection refused` from
a wrong port versus from a dead container — match strongly and wrongly.

Cosine similarity models **text**. Deja Vu models **problem structure**.

### This is measurable, not rhetorical

`test_engine.py` runs with no API key and asserts the claim:

```
TEST 1  structural match vs. closer-worded decoy
  async-python   score=0.673  cosine=0.600  ['same root cause: async-lifecycle', 'shared: gather']
  config-decoy   score=0.116  cosine=0.775  ['closely worded']

  the decoy has the HIGHER raw cosine (0.775) and still loses.
```

The same query run against a production semantic-memory API scores the correct memory at **0.29**
and an unrelated one at **0.15** — barely separated. Deja Vu separates them by 20×.

---

## How it works

| Stage | What happens |
|---|---|
| **Dual extraction** | One LLM call per capture returns a structural fingerprint — root-cause category, domain, entities, symptom, trigger condition, severity — alongside the vector. |
| **Write-time triage** | A reusability score decides what is worth keeping at all. One-off typos are rejected, with the reason shown. |
| **Hybrid retrieval** | `semantic + root-cause + entity-overlap + domain`, damped by confidence. Every hit returns *why* it matched. |
| **Confidence decay** | Memories fade on a 30-day half-life and strengthen when confirmed. Untouched ones auto-archive. |
| **Consolidation** | Three or more memories sharing a root cause — across languages — promote into one generalized *pattern memory*: the habit underneath the incidents. |
| **Negative memory** | Failed attempts are stored too: *"you tried A and B, neither worked; C did."* |
| **Ambient surfacing** | No search box. A debounced probe fires as you type and the nudge comes to you. |

These map onto the problem statement's advanced challenge in its own order — *what* is worth
remembering, *when* a memory is relevant, and *how confidently* it should be surfaced.

### The detail that makes it work

`root_cause_category` is drawn from a **closed list of fifteen**, enforced through a JSON-schema
`enum` and backed by a written glossary in the extraction prompt. Both halves are necessary: without
the enum the model invents categories and every memory lands in its own bucket; without the glossary
the *same* bug gets classified `async-lifecycle` on capture and `resource-leak` on probe, and
structural matching silently stops working.

---

## Architecture

```
capture ──> fingerprint (LLM, enum-locked) ──> triage ──> SQLite ──> consolidator
                                                 │           │
                                            rejected         └──> Memcode (async write-through)
                                          with a reason
probe ────> fingerprint ──> hybrid score, damped by confidence ──> nudge (bar + why)
                                    ▲                         │
                                    └──── confirm / reject ────┘
```

Everything on the critical path is local. The Memcode write-through is asynchronous and never
awaited, so a slow ingest queue cannot stall a capture.

| Layer | Choice |
|---|---|
| Interface | React + Vite |
| Engine | FastAPI |
| Reasoning | `gpt-4.1-mini` via the Memcode router (or Claude — the provider is swappable) |
| Vectors | Local hashing vectorizer, Voyage AI behind the same function |
| Storage | SQLite + numpy brute-force cosine |
| Durable recall | Memcode Memory API v2 |

Confidence **damps** relevance rather than gating it, scaling it between 0.65 and 1.0. Multiplying
outright was wrong: once memories aged, the product could no longer reach the surface threshold at
all, so a 90-day-old memory that matched perfectly was silenced instead of merely quietened.

The surface threshold is placed by measurement rather than taste. The score distribution is
**bimodal**: against a seeded store, a root-cause match scores 0.37–0.50 while unrelated input
scores below 0.05, with nothing in between. The cut sits at 0.30 — inside that empty gap, rather
than at the edge of the signal cluster where a hundredth of a point would decide whether the system
speaks. Measured across five identical probes the signal was stable at 0.374 and noise at 0.022.

### A known limit

Classification is stable for inputs that sit squarely inside the vocabulary — async lifetimes, null
handling, encoding, auth scope, build tooling — and reliably returns `other` for clear nonsense. It
is **not** stable at the edges: a CSS-layout question was observed classifying as `other` on some
runs and `config-drift` on others, against an identical engine and prompt. Root cause is weighted
heavily, so a wrong one produces a confident match to an unrelated memory. Ambiguous failure modes
with no good home in the fifteen categories are the weak spot, and widening the vocabulary is the
fix rather than more prompt tuning.

Retrieval weights are **backend-dependent** (`dejavu/config.py` → `PROFILES`). A neural embedding
scores a same-cause-different-wording pair around 0.6; the local lexical vectorizer scores that same
pair near zero, because the two bugs genuinely share no words. A single weight profile across both
would make cross-language recall impossible.

---

## The interface

Four screens, on top of the eight endpoints.

**Workbench** is the default, and deliberately the one with no search button. A debounced probe
fires as you type; if a stored memory matches closely enough, a nudge arrives on its own with a
confidence bar and a line naming which fingerprint fields matched. Four one-click examples sit
underneath for anyone who has not hit a bug in the last five minutes — they fill the box and
nothing else, so the same extraction and scoring run as on typed input. The fourth is deliberately
outside the store and should produce nothing: a memory that answers everything is not judging
anything.

**Capture** shows its working: after saving, the extracted fingerprint and the triage verdict
appear, including when a memory is *refused* and why.

**Memory shelf** lists everything with live confidence. Pattern memories are styled apart and
expand to the incidents they absorbed; archived memories stay visible but dimmed, because a memory
having faded is itself worth seeing.

**Memory map** renders the whole store as a rotatable 3D constellation. Nothing there is
decorative — position places a memory in the cluster of its root cause, size is reusability,
brightness is confidence, colour separates incidents from patterns, and links join a pattern to
what it absorbed. It is drawn with a hand-rolled perspective projection on a 2D canvas, so it adds
no dependencies.

## Running it

```bash
cp .env.example .env          # add your keys
pip install -r dejavu/requirements.txt
python load_seeds.py          # optional: populate with example memories
uvicorn dejavu.main:app --reload
```

```bash
cd web && npm install && npm run dev
```

The engine serves on `:8000` with interactive docs at `/docs`; the interface on `:5173`.

Only one key is strictly required — `MEMCODE_API_KEY` (or `ANTHROPIC_API_KEY`) for fingerprint
extraction. Vectors fall back to the local backend, so the system runs with the network off.

## In the terminal

The nudge can arrive where the failure happens. `dejavu_cli.py` is standard-library only:

```bash
python dejavu_cli.py watch -- pytest -x            # runs your command; if it fails, checks the error against your memories
python dejavu_cli.py probe "KeyError: 'user'"      # ask about a problem directly (or pipe it in)
python dejavu_cli.py capture --error "..." --fix "..." --tried "what did not work"
```

`watch` reads both output streams (the command sees pipes, so it may drop colour). It passes the wrapped command's exit code straight through, and never blocks or breaks it:
if the engine is down it says so in one line and carries on. `DEJAVU_URL` points it at another engine.

## Docker

```bash
cp .env.example .env && docker compose up --build      # interface and engine on http://localhost:8000
```

One image builds the interface and serves it together with the engine; memories persist in a
volume. The API has no login, so the compose file publishes it on this machine only and turns the `/debug/*` time-machine endpoints off, since they can age or
un-archive every memory. Set `DEJAVU_DEBUG=1` for a demo.

| Variable | Default | Effect |
|---|---|---|
| `DEJAVU_DB` | `./dejavu.db` | database location (a mounted volume in Docker, a temp file in tests) |
| `DEJAVU_DEBUG` | `1` | `0` removes `/debug/advance-time` and `/debug/restore` |

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests        # 21 offline tests: the HTTP API, consolidation, decay, the terminal client
python test_engine.py         # retrieval discrimination + decay, no API key needed
python test_extract.py        # live fingerprint extraction and triage (needs a key)
python test_flow.py           # end-to-end walk against a running engine
python verify_memcode.py      # Memcode connectivity and ingest latency
```

`test_flow.py` is the one that matters most: it exercises the pieces in the order a person actually
uses them, which is where the interactions between decay, consolidation and retrieval show up. A
representative run against a seeded store:

```
a cross-language query reaches a memory it shares no wording with
  read as async-lifecycle / javascript
  top: 0.461  Using resource after shutdown during background job drain
  why: ['same root cause: async-lifecycle']
  PASS  matched on root cause, not wording - semantic similarity was only 0.272

decay fades memories, and a strong match still surfaces afterwards
  archived by the sweep: 5
  confidence now spans 0.17 to 0.25
  PASS  a faded memory can still surface - 0.479 at confidence 0.22

consolidation produced a cross-language pattern
  "Premature resource closure amid concurrent usage"
    absorbed 3 incidents across ['go', 'javascript', 'python']
```

## API

| Method | Path | |
|---|---|---|
| `GET` | `/health` | provider, vector backend, threshold, counts |
| `POST` | `/memories` | capture → fingerprint → triage → store → maybe consolidate |
| `GET` | `/memories` | list, with confidence decayed to now |
| `PATCH` `DELETE` | `/memories/{id}` | edit, delete |
| `POST` | `/probe` | the ambient hook — error in, scored hits with reasons out |
| `POST` | `/memories/{id}/confirm` | reinforce: boost confidence, reset the decay clock |
| `POST` | `/memories/{id}/reject` | weaken, archive if it drops through the floor |
| `POST` | `/debug/advance-time` | fast-forward the clock so a 30-day half-life can be observed |
| `POST` | `/debug/restore` | undo the above: full confidence, nothing archived |

## Operational notes

`uvicorn --reload` runs its worker through `multiprocessing`, so a process matching only `uvicorn`
is not the one holding the database. If `load_seeds.py` fails with `WinError 32`, an orphaned
`python.exe` running `multiprocessing.spawn` still has `dejavu.db` open — stop that one too. The
same orphan will keep serving stale configuration after an edit, which looks like a change that
did not take effect.

Fast-forwarding the clock is destructive in one direction: the sweep archives whatever falls
through the confidence floor. `POST /debug/restore` puts it back, and the interface exposes it as a
**restore** button that appears once the clock has been advanced.

## Notes on the Memcode integration

The published API docs disagree with the running service in two places, both handled in
`dejavu/memcode.py`: keys carry the prefix `memory_` rather than the documented `mc_live_`, and
search results arrive under `data.results` while the documented `data.memory_results` is always
empty with a correct `total` beside it.
