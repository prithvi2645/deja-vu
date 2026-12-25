"""Tunables and the closed vocabularies the fingerprint is constrained to."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
VOYAGE_API_KEY = os.getenv("VOYAGE_API_KEY", "")

MODEL = "claude-opus-5"
EMBED_MODEL = "voyage-3.5-lite"
EMBED_DIM = 1024

# DEJAVU_DB lets a container keep its database on a mounted volume and lets tests
# use a throwaway file instead of the developer's real memories.
DB_PATH = Path(os.getenv("DEJAVU_DB") or Path(__file__).resolve().parent.parent / "dejavu.db")

# /debug/* can age every memory and un-archive them all. Handy for a demo, wrong for a
# shared deployment, so it can be switched off with DEJAVU_DEBUG=0.
DEBUG_ENDPOINTS = os.getenv("DEJAVU_DEBUG", "1") != "0"

# --- Closed vocabularies -------------------------------------------------
# These MUST stay closed. If the model is allowed to invent categories, every
# memory lands in its own bucket, root-cause matching degrades to noise, and
# the whole structural half of retrieval dies silently.
ROOT_CAUSES = [
    "async-lifecycle", "state-mutation", "type-coercion", "null-undefined-handling",
    "config-drift", "env-mismatch", "dependency-version", "auth-scope",
    "race-condition", "off-by-one", "resource-leak", "encoding-serialization",
    "api-contract-mismatch", "build-toolchain", "other",
]

DOMAINS = [
    "python", "javascript", "typescript", "java", "go", "rust", "c-cpp", "csharp",
    "sql", "shell", "devops", "cloud", "mobile", "web-frontend", "data", "other",
]

GENERALITY = ["one-off", "recurring", "structural"]

# --- Retrieval -----------------------------------------------------------
# Two weight profiles, because the semantic term means different things depending
# on what produced the vector. A neural embedding scores a same-cause-different-
# wording pair around 0.5-0.7; the lexical vectorizer scores that same pair near
# zero, since the two bugs genuinely share no words. Reusing one profile across
# both would silently make cross-language recall impossible on the local backend.
PROFILES = {
    "voyage": {
        "semantic": 0.45, "root_cause": 0.25, "entities": 0.20, "domain": 0.10,
        "surface_threshold": 0.62, "cluster_cohesion": 0.45,
    },
    "lexical": {
        # Root cause carries this profile on purpose. Across languages it is often
        # the ONLY term that fires: a Python memory holds {aiohttp, clientsession}
        # while a JavaScript query holds {promise.all, socket}, so entity overlap
        # is zero and lexical similarity is near zero. If a same-root-cause match
        # cannot clear the threshold on that term alone, the cross-language recall
        # this system exists for does not work - so it is weighted to.
        #
        # The threshold sits at 0.30 because the score distribution here is
        # bimodal, not continuous: measured against a seeded store, a root-cause
        # match scores 0.37-0.50 while unrelated input scores below 0.05, with
        # nothing in between. The cut belongs in that empty gap rather than at the
        # edge of the signal cluster, where a hundredth of a point would decide
        # whether the system speaks.
        "semantic": 0.15, "root_cause": 0.50, "entities": 0.25, "domain": 0.10,
        "surface_threshold": 0.30, "cluster_cohesion": 0.02,
    },
}

KEEP_THRESHOLD = 0.35         # reusability below this -> not worth remembering

# How much a memory's confidence is allowed to suppress its relevance.
# Multiplying relevance by confidence outright was wrong: once memories aged, the
# product could no longer reach the surface threshold at all, so a 90-day-old
# memory that matched perfectly was silenced rather than merely quietened. Decay
# should change how loudly a memory speaks, not whether it may speak. Confidence
# now scales relevance between CONFIDENCE_WEIGHT_FLOOR and 1.0. The floor is set
# so that a same-root-cause match still clears the surface threshold after roughly
# two half-lives, which is the point at which the old behaviour went silent.
CONFIDENCE_WEIGHT_FLOOR = 0.65

# --- Confidence decay ----------------------------------------------------
HALF_LIFE_DAYS = 30.0
CONFIRM_BOOST = 0.20
REJECT_PENALTY = 0.30
ARCHIVE_FLOOR = 0.15
CONFIDENCE_MIN = 0.05

# --- Consolidation -------------------------------------------------------
CLUSTER_MIN_SIZE = 3
