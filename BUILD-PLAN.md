# Mistake-Memo AI — Build Reference

## 0. First 10 minutes
- [ ] `ANTHROPIC_API_KEY` from console.anthropic.com  (NOT currently set)
- [ ] `VOYAGE_API_KEY` from voyageai.com  (Anthropic has NO embeddings endpoint)
- [ ] `.env` at repo root, `.env` in `.gitignore` BEFORE first commit
- [ ] `pip install anthropic fastapi "uvicorn[standard]" httpx numpy python-dotenv`
- [ ] `npm create vite@latest web -- --template react-ts`
- [ ] Write 12 seed memories from REAL bugs you've hit. Do not let an LLM invent them.

Model ID: `claude-opus-5` (exact, no date suffix)
Embedding model: `voyage-3.5-lite`
DO NOT use local sentence-transformers/torch — Python 3.14.3, wheels unreliable.
numpy 2.4.2 confirmed working.

## 1. root_cause_category enum (CLOSED LIST — enforce via structured outputs)
async-lifecycle · state-mutation · type-coercion · null-undefined-handling
config-drift · env-mismatch · dependency-version · auth-scope
race-condition · off-by-one · resource-leak · encoding-serialization
api-contract-mismatch · build-toolchain · other

If the LLM freestyles categories, category matching dies silently. This enum is load-bearing.

## 2. Schema
```sql
CREATE TABLE memories (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,              -- 'raw' | 'pattern'
  title TEXT NOT NULL,
  context TEXT,
  error_text TEXT,
  resolution TEXT,
  failed_attempts TEXT,            -- JSON array (negative memory)
  fingerprint TEXT NOT NULL,       -- JSON object
  embedding BLOB NOT NULL,         -- float32 numpy bytes
  reusability REAL NOT NULL,       -- 0..1, write-time triage
  confidence REAL NOT NULL,        -- 0..1, decays + reinforces
  hit_count INTEGER DEFAULT 0,
  confirm_count INTEGER DEFAULT 0,
  reject_count INTEGER DEFAULT 0,
  created_at REAL NOT NULL,
  reinforced_at REAL NOT NULL,
  archived INTEGER DEFAULT 0,
  parent_id TEXT
);
```

## 3. Fingerprint shape
```json
{
  "domain": "python",
  "root_cause_category": "async-lifecycle",
  "entities": ["aiohttp", "ClientSession", "asyncio.gather"],
  "symptom": "RuntimeError: Session is closed",
  "trigger_condition": "session context manager exits before gathered tasks await",
  "severity": 4,
  "generality": "structural"
}
```

## 4. Scoring — write this FIRST, it is the project
```python
base = 0.45*semantic_cosine + 0.25*root_cause_match + 0.20*entity_jaccard + 0.10*domain_match
final = base * current_confidence(mem)
SURFACE_THRESHOLD = 0.62
```
Always return `reasons: list[str]` alongside the score — the nudge must explain WHY it matched.

## 5. Decay
```python
HALF_LIFE_DAYS = 30
LAMBDA = math.log(2) / HALF_LIFE_DAYS

def current_confidence(mem, now=None):
    days = ((now or time.time()) - mem.reinforced_at) / 86400
    return max(0.05, mem.confidence * math.exp(-LAMBDA * days))

confirm: confidence = min(1.0, current + 0.20); reinforced_at = now
reject:  confidence = max(0.05, current - 0.30); archive if < 0.15
```

## 6. Consolidation trigger
Group active raw memories by (root_cause_category, domain).
If group size >= 3 AND mean pairwise cosine >= 0.70:
  -> one Claude call -> pattern memory (kind='pattern')
  -> set parent_id on children
  -> retrieval shows pattern + "consolidated from N incidents", suppresses children

## 7. Endpoints (7 total, no more)
POST   /memories                  capture -> fingerprint -> embed -> triage -> store -> maybe-consolidate
GET    /memories                  list with live-decayed confidence
PATCH  /memories/{id}             edit
DELETE /memories/{id}             delete
POST   /probe                     ambient hook: error text -> ranked hits + confidence + reasons
POST   /memories/{id}/confirm     reinforce
POST   /memories/{id}/reject      weaken
POST   /debug/advance-time?days=N DEMO ONLY — makes decay visible on stage

## 8. Frontend — 3 screens
1. Workbench  — big textarea, debounce 700ms -> /probe -> nudge slides in. NO SEARCH BUTTON.
2. Capture    — title/context/error/resolution/failed_attempts; show fingerprint + triage verdict on save
3. Shelf      — cards w/ live confidence bars; patterns distinct + expandable; archived greyed

## 9. Timeline
0:00-0:30  keys, deps, both servers up, seed data written by hand
0:30-1:30  engine CLI-only: capture -> fingerprint -> embed -> triage -> sqlite
1:30-2:15  relevance() + decay, tested from CLI       <-- THE PROJECT
2:15-3:00  the 7 endpoints
3:00-4:15  React: workbench, capture, shelf
4:15-4:45  consolidation + time machine
4:45-5:15  seeds, threshold tune, polish, REHEARSE TWICE
5:15-5:45  README, diagram, pitch
5:45-6:00  buffer — touch nothing new

## 10. Cut-lines (sacrifice in this order)
1. consolidation
2. negative memory UI (keep the DB field)
3. time-machine demo (explain decay verbally)
NEVER BUILD: auth, multi-user, cloud deploy, dark mode, mobile, realtime collab.
Demo on localhost. Teams lose to hour-5 deploys.

## 11. Demo script (6 min)
1. 0:30 hook — "who's re-solved a bug they'd already solved?"
2. 1:00 capture — fingerprint extracts live, reusability 0.83 -> KEPT
3. 0:30 triage — capture a typo, 0.12 -> NOT WORTH REMEMBERING
4. 1:30 THE MOMENT — paste a differently-worded same-root-cause error. Say nothing.
        Nudge appears unprompted. Then: "I never searched. It noticed." PAUSE.
5. 0:45 negative memory — "you tried A and B, neither worked. C did."
6. 0:45 decay — advance 45 days, bars drain, one archives; confirm another, snaps back
7. 0:45 consolidation — the pattern memory
8. 0:30 close — "Most memory answers when you ask. Ours speaks when you don't."

## 12. Risks
- wifi dies         -> cache embeddings; DEMO_OFFLINE=1 flag w/ precomputed fingerprints for 3 scripted inputs. BUILD AT 5:00.
- category drift    -> structured outputs enum + fallback to "other"
- threshold misfire -> rehearse with exact demo inputs; FREEZE at 5:15
- probe feels slow  -> skeleton nudge immediately, fill on response
- scope creep       -> read the cut-line list out loud at 4:15
