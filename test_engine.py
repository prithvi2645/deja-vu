"""Proves the two claims Deja Vu rests on, without needing any API key.

1. A memory with the SAME ROOT CAUSE but different wording and a different
   language outranks a decoy whose text is nearly identical to the query.
   That is the false-negative/false-positive pair that plain cosine gets wrong.
2. Confidence decays on a 30-day half-life and recovers on confirmation.
"""
import os, tempfile, time
import numpy as np

from dejavu.store import MemoryStore, Memory
from dejavu import relevance as R, config

p = os.path.join(tempfile.gettempdir(), "dv_test.db")
if os.path.exists(p):
    os.remove(p)
store = MemoryStore(p)


def unit(vals):
    e = np.zeros(config.EMBED_DIM, dtype=np.float32)
    e[: len(vals)] = vals
    return e / np.linalg.norm(e)


def add(mid, cause, domain, ents, vec, conf=1.0):
    now = time.time()
    return store.add(Memory(
        id=mid, kind="raw", title=mid, context="", error_text="",
        resolution="the fix for " + mid, failed_attempts=[],
        fingerprint={"root_cause_category": cause, "domain": domain, "entities": ents},
        embedding=unit(vec), reusability=0.8, confidence=conf,
        created_at=now, reinforced_at=now))


# A Python asyncio bug, and a config bug whose WORDING sits closer to the query.
add("async-python", "async-lifecycle", "python", ["asyncio", "gather"], [1, 0, 0])
add("config-decoy", "config-drift", "devops", ["nginx", "port"], [0.97, 0.24, 0])

# Query: a JavaScript promise race. Different language, different words,
# same underlying root cause as async-python.
query_fp = {"root_cause_category": "async-lifecycle", "domain": "javascript",
            "entities": ["promise", "gather"]}
query_emb = unit([0.6, 0.8, 0])

print("=" * 68)
print("TEST 1  structural match vs. closer-worded decoy")
print("=" * 68)
hits = R.search(store, query_fp, query_emb, threshold=0.0)
for h in hits:
    print(f"  {h.memory.id:14s} score={h.score:.3f}  cosine={h.semantic:.3f}  {h.reasons}")

top = hits[0].memory.id
decoy = next(h for h in hits if h.memory.id == "config-decoy")
print()
print(f"  decoy has the HIGHER raw cosine ({decoy.semantic:.3f}) and still loses.")
assert top == "async-python", "structural terms failed to outrank the decoy"
print("  PASS - retrieval is matching problem shape, not wording.")

print()
print("=" * 68)
print("TEST 2  confidence decay and reinforcement")
print("=" * 68)
m = store.get("async-python")
for days in (0, 15, 30, 60, 120):
    m.reinforced_at = time.time() - days * 86400
    print(f"  {days:3d} days untouched -> confidence {R.current_confidence(m):.3f}")

m.reinforced_at = time.time() - 90 * 86400
faded = R.current_confidence(m)
after = R.confirm(store, m)
print(f"\n  faded to {faded:.3f}, user confirms -> {after:.3f}")
assert after > faded, "confirmation did not reinforce"
assert abs(R.current_confidence(store.get('async-python'), time.time() + 30*86400)
           - after / 2) < 0.02, "half-life is not 30 days"
print("  PASS - decays on a 30-day half-life, recovers on confirmation.")

store.conn.close()
os.remove(p)
print("\nAll engine tests passed.")
