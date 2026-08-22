CREATE TABLE IF NOT EXISTS memories (
  id              TEXT PRIMARY KEY,
  kind            TEXT NOT NULL DEFAULT 'raw',      -- 'raw' | 'pattern'
  title           TEXT NOT NULL,
  context         TEXT,
  error_text      TEXT,
  resolution      TEXT,
  failed_attempts TEXT NOT NULL DEFAULT '[]',       -- JSON array (negative memory)
  fingerprint     TEXT NOT NULL,                    -- JSON object
  embedding       BLOB NOT NULL,                    -- float32 bytes
  reusability     REAL NOT NULL,
  confidence      REAL NOT NULL,
  hit_count       INTEGER NOT NULL DEFAULT 0,
  confirm_count   INTEGER NOT NULL DEFAULT 0,
  reject_count    INTEGER NOT NULL DEFAULT 0,
  created_at      REAL NOT NULL,
  reinforced_at   REAL NOT NULL,
  archived        INTEGER NOT NULL DEFAULT 0,
  parent_id       TEXT
);

CREATE INDEX IF NOT EXISTS idx_active ON memories(archived, kind);
CREATE INDEX IF NOT EXISTS idx_parent ON memories(parent_id);
