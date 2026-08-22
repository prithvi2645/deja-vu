"""SQLite persistence.

Brute-force cosine over a few hundred memories is sub-millisecond in numpy, so a
vector database buys nothing at this scale and costs setup risk. Everything goes
through this class, which keeps the door open to pgvector or Chroma later without
touching callers.
"""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from . import config


@dataclass
class Memory:
    id: str
    kind: str
    title: str
    context: str
    error_text: str
    resolution: str
    failed_attempts: list[str]
    fingerprint: dict[str, Any]
    embedding: np.ndarray
    reusability: float
    confidence: float
    hit_count: int = 0
    confirm_count: int = 0
    reject_count: int = 0
    created_at: float = field(default_factory=time.time)
    reinforced_at: float = field(default_factory=time.time)
    archived: int = 0
    parent_id: str | None = None


def _row_to_memory(r: sqlite3.Row) -> Memory:
    return Memory(
        id=r["id"], kind=r["kind"], title=r["title"], context=r["context"] or "",
        error_text=r["error_text"] or "", resolution=r["resolution"] or "",
        failed_attempts=json.loads(r["failed_attempts"]),
        fingerprint=json.loads(r["fingerprint"]),
        embedding=np.frombuffer(r["embedding"], dtype=np.float32),
        reusability=r["reusability"], confidence=r["confidence"],
        hit_count=r["hit_count"], confirm_count=r["confirm_count"],
        reject_count=r["reject_count"], created_at=r["created_at"],
        reinforced_at=r["reinforced_at"], archived=r["archived"],
        parent_id=r["parent_id"],
    )


class MemoryStore:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path or config.DB_PATH)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        schema = (Path(__file__).resolve().parent / "schema.sql").read_text()
        self.conn.executescript(schema)
        self.conn.commit()

    # --- writes ----------------------------------------------------------
    def add(self, m: Memory) -> Memory:
        if not m.id:
            m.id = uuid.uuid4().hex[:12]
        self.conn.execute(
            """INSERT INTO memories (id, kind, title, context, error_text, resolution,
                 failed_attempts, fingerprint, embedding, reusability, confidence,
                 hit_count, confirm_count, reject_count, created_at, reinforced_at,
                 archived, parent_id)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (m.id, m.kind, m.title, m.context, m.error_text, m.resolution,
             json.dumps(m.failed_attempts), json.dumps(m.fingerprint),
             m.embedding.astype(np.float32).tobytes(), m.reusability, m.confidence,
             m.hit_count, m.confirm_count, m.reject_count, m.created_at,
             m.reinforced_at, m.archived, m.parent_id),
        )
        self.conn.commit()
        return m

    def update(self, mem_id: str, **fields: Any) -> None:
        if not fields:
            return
        for k in ("failed_attempts", "fingerprint"):
            if k in fields and not isinstance(fields[k], str):
                fields[k] = json.dumps(fields[k])
        cols = ", ".join(f"{k} = ?" for k in fields)
        self.conn.execute(f"UPDATE memories SET {cols} WHERE id = ?",
                          (*fields.values(), mem_id))
        self.conn.commit()

    def delete(self, mem_id: str) -> None:
        self.conn.execute("DELETE FROM memories WHERE id = ?", (mem_id,))
        self.conn.commit()

    def shift_time(self, days: float) -> int:
        """Fast-forward the clock: age every memory by `days`.

        A 30-day half-life cannot be observed in a short session otherwise.
        """
        delta = days * 86400
        cur = self.conn.execute(
            "UPDATE memories SET reinforced_at = reinforced_at - ?, created_at = created_at - ?",
            (delta, delta))
        self.conn.commit()
        return cur.rowcount

    # --- reads -----------------------------------------------------------
    def get(self, mem_id: str) -> Memory | None:
        r = self.conn.execute("SELECT * FROM memories WHERE id = ?", (mem_id,)).fetchone()
        return _row_to_memory(r) if r else None

    def all(self, *, include_archived: bool = False) -> list[Memory]:
        sql = "SELECT * FROM memories"
        if not include_archived:
            sql += " WHERE archived = 0"
        sql += " ORDER BY created_at DESC"
        return [_row_to_memory(r) for r in self.conn.execute(sql)]

    def active_raw(self) -> list[Memory]:
        """Raw memories not yet absorbed into a pattern — the consolidation pool."""
        return [m for m in self.all() if m.kind == "raw" and m.parent_id is None]
