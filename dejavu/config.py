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

DB_PATH = Path(__file__).resolve().parent.parent / "dejavu.db"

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
        "semantic": 0.15, "root_cause": 0.42, "entities": 0.30, "domain": 0.13,
        "surface_threshold": 0.40, "cluster_cohesion": 0.02,
    },
}

KEEP_THRESHOLD = 0.35         # reusability below this -> not worth remembering

# How much a memory's confidence is allowed to suppress its relevance.
# Multiplying relevance by confidence outright was wrong: once memories aged, the
# product could no longer reach the surface threshold at all, so a 90-day-old
# memory that matched perfectly was silenced rather than merely quietened. Decay
# should change how loudly a memory speaks, not whether it may speak. Confidence
# now scales relevance between CONFIDENCE_WEIGHT_FLOOR and 1.0.
CONFIDENCE_WEIGHT_FLOOR = 0.55

# --- Confidence decay ----------------------------------------------------
HALF_LIFE_DAYS = 30.0
CONFIRM_BOOST = 0.20
REJECT_PENALTY = 0.30
ARCHIVE_FLOOR = 0.15
CONFIDENCE_MIN = 0.05

# --- Consolidation -------------------------------------------------------
CLUSTER_MIN_SIZE = 3
