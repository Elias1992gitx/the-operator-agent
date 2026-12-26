"""Saved state on disk, so a restart still knows what was answered and done.

Adapted from the Week 2 harness (traffic/idempotency.py).
"""

import json
import os
import sqlite3
from typing import Any


class Store:
    """A small key-value store of JSON values, grouped by name."""

    def __init__(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS kv (ns TEXT, key TEXT, value TEXT, PRIMARY KEY (ns, key))"
        )
        os.chmod(path, 0o600)  # holds run tokens

    def get(self, ns: str, key: str) -> Any | None:
        row = self.db.execute("SELECT value FROM kv WHERE ns = ? AND key = ?", (ns, key)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, ns: str, key: str, value: Any) -> None:
        self.db.execute("INSERT OR REPLACE INTO kv VALUES (?, ?, ?)", (ns, key, json.dumps(value)))

    def put_first(self, ns: str, key: str, value: Any) -> Any:
        """Save value unless one is already there. Returns the one that is kept."""
        self.db.execute("INSERT OR IGNORE INTO kv VALUES (?, ?, ?)", (ns, key, json.dumps(value)))
        return self.get(ns, key)

    def delete(self, ns: str, key: str) -> None:
        self.db.execute("DELETE FROM kv WHERE ns = ? AND key = ?", (ns, key))

    def items(self, ns: str) -> list[tuple[str, Any]]:
        rows = self.db.execute("SELECT key, value FROM kv WHERE ns = ? ORDER BY rowid", (ns,))
        return [(k, json.loads(v)) for k, v in rows.fetchall()]
