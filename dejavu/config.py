"""Tunables and the closed vocabularies the fingerprint is constrained to."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
VOYAGE_API_KEY = os.getenv("VOYAGE_API_KEY", "")
DEMO_OFFLINE = os.getenv("DEMO_OFFLINE", "0") == "1"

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
W_SEMANTIC = 0.45
W_ROOT_CAUSE = 0.25
W_ENTITIES = 0.20
W_DOMAIN = 0.10

SURFACE_THRESHOLD = 0.62      # freeze this before the demo; do not tune live
KEEP_THRESHOLD = 0.35         # reusability below this -> not worth remembering

# --- Confidence decay ----------------------------------------------------
HALF_LIFE_DAYS = 30.0
CONFIRM_BOOST = 0.20
REJECT_PENALTY = 0.30
ARCHIVE_FLOOR = 0.15
CONFIDENCE_MIN = 0.05

# --- Consolidation -------------------------------------------------------
CLUSTER_MIN_SIZE = 3
CLUSTER_MIN_COHESION = 0.70
