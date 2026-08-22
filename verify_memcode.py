"""One-shot check that MEMCODE_MEMORY_KEY works, and how slow ingest really is.

The async ingest is the one genuine demo risk in the Memcode integration, so this
measures it rather than assuming.
"""
import time
from dotenv import load_dotenv

load_dotenv()
from dejavu import memcode

if not memcode.available():
    raise SystemExit("MEMCODE_MEMORY_KEY not set in .env - add it and re-run.")

print("base URL:", memcode.BASE)
print()

print("1. listing existing memories ...")
try:
    items = memcode.list_memories(limit=5)
    print(f"   OK - {len(items)} memory/memories visible")
except Exception as e:
    raise SystemExit(f"   FAILED: {e}")

print()
print("2. ingesting a probe memory (timing the async queue) ...")
fp = {"root_cause_category": "async-lifecycle", "domain": "python",
      "entities": ["aiohttp", "asyncio.gather"]}
t0 = time.time()
job_id, settled = memcode.ingest_and_wait(
    "aiohttp session closed before gather finished",
    "RuntimeError: Session is closed",
    "Move the ClientSession context manager to wrap the gather call.",
    fp)
elapsed = time.time() - t0
print(f"   job {job_id} - settled={settled} in {elapsed:.1f}s")
if not settled:
    print("   WARNING: still queued. Capture is eventually-consistent;")
    print("            do not capture-then-immediately-probe in the demo.")

print()
print("3. searching for it by DIFFERENT wording ...")
hits = memcode.search("promise race condition - connection used after close", top_k=5)
for h in hits:
    fpr = h["fingerprint"]
    tag = fpr["root_cause_category"] if fpr else "-"
    print(f"   score={h['score']:.3f}  [{tag}]  {h['content'][:70]}...")
if not hits:
    print("   no hits yet (ingest may still be settling)")

print()
print("Memcode is wired up.")
