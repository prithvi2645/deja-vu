"""Load seeds.json into the store, ageing them so the shelf looks lived-in.

Populate a store with example memories:

    python load_seeds.py            # fresh database
    python load_seeds.py --keep     # add to whatever is already there

Every seed goes through the real capture path — the same fingerprint extraction and
the same triage the UI uses. Nothing here is inserted directly into the database.
The typo in the seed file is deliberate: triage should reject it, which is the
simplest way to check that the write-time filter is actually running.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from dejavu import config, consolidate, embeddings  # noqa: E402
from dejavu.fingerprint import extract  # noqa: E402
from dejavu.store import Memory, MemoryStore  # noqa: E402

ROOT = Path(__file__).resolve().parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true",
                    help="keep existing memories instead of starting clean")
    ap.add_argument("--file", default="seeds.json")
    args = ap.parse_args()

    db = Path(config.DB_PATH)
    if not args.keep and db.exists():
        db.unlink()
        print(f"cleared {db.name}")

    seeds = json.loads((ROOT / args.file).read_text(encoding="utf-8"))
    store = MemoryStore()

    kept = rejected = 0
    for i, seed in enumerate(seeds, 1):
        fp = extract(
            context=seed.get("context", ""),
            error_text=seed.get("error_text", ""),
            resolution=seed.get("resolution", ""),
            failed_attempts=seed.get("failed_attempts", []),
        )

        if fp["reusability"] < config.KEEP_THRESHOLD:
            rejected += 1
            print(f"{i:2d}. rejected {fp['reusability']:.2f}  {fp['title'][:52]}")
            continue

        # Spread the seeds over about a month so the shelf shows a real range of
        # confidence rather than a wall of 1.00 - but not so far back that decay
        # leaves everything faded before the store has been used at all.
        age_days = random.uniform(1, 34)
        stamp = time.time() - age_days * 86400

        store.add(Memory(
            id="", kind="raw", title=fp["title"],
            context=seed.get("context", ""), error_text=seed.get("error_text", ""),
            resolution=seed.get("resolution", ""),
            failed_attempts=seed.get("failed_attempts", []),
            fingerprint=fp,
            embedding=embeddings.embed_memory(
                fp["title"], seed.get("error_text", ""),
                seed.get("resolution", ""), fp),
            reusability=fp["reusability"], confidence=1.0,
            created_at=stamp, reinforced_at=stamp))
        kept += 1
        print(f"{i:2d}. kept     {fp['reusability']:.2f}  "
              f"[{fp['root_cause_category']}] {fp['title'][:44]}")

    patterns = consolidate.run(store)
    for p in patterns:
        print(f"    pattern: {p.title}")

    print(f"\n{kept} kept, {rejected} rejected, {len(patterns)} pattern(s)")
    print(f"vector backend: {embeddings.backend()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
