from __future__ import annotations
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any, Iterator

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runtime_state (key TEXT PRIMARY KEY, value_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
 event_id TEXT PRIMARY KEY, event_type TEXT NOT NULL, timestamp TEXT NOT NULL,
 run_id TEXT NOT NULL, trace_id TEXT NOT NULL, mission_id TEXT, task_id TEXT,
 source TEXT NOT NULL, module TEXT NOT NULL, operation_id TEXT, payload_json TEXT NOT NULL,
 metadata_json TEXT NOT NULL, architecture_version TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_type_time ON events(event_type, timestamp);
CREATE INDEX IF NOT EXISTS idx_events_run ON events(run_id, timestamp);
CREATE TABLE IF NOT EXISTS operations (operation_id TEXT PRIMARY KEY, event_id TEXT NOT NULL, result_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS side_effects (
 operation_id TEXT PRIMARY KEY, effect_type TEXT NOT NULL, status TEXT NOT NULL,
 result_json TEXT, error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS registry_items (
 registry_name TEXT NOT NULL, item_id TEXT NOT NULL, status TEXT NOT NULL,
 payload_json TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY(registry_name,item_id)
);
CREATE TABLE IF NOT EXISTS missions (mission_id TEXT PRIMARY KEY, status TEXT NOT NULL, payload_json TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tasks (mission_id TEXT NOT NULL, task_id TEXT NOT NULL, status TEXT NOT NULL, payload_json TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY(mission_id,task_id));
CREATE TABLE IF NOT EXISTS checkpoints (checkpoint_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS memory_records (
 memory_id TEXT PRIMARY KEY, validation_state TEXT NOT NULL, content TEXT NOT NULL,
 source TEXT NOT NULL, provenance TEXT NOT NULL, confidence TEXT NOT NULL,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'ACTIVE'
);
CREATE TABLE IF NOT EXISTS notifications (
 notification_id TEXT PRIMARY KEY, dedupe_key TEXT NOT NULL UNIQUE, run_id TEXT NOT NULL,
 event_type TEXT NOT NULL, channel TEXT NOT NULL, content TEXT NOT NULL,
 state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL, last_error TEXT
);
CREATE TABLE IF NOT EXISTS learning_episodes (
 learning_episode_id TEXT PRIMARY KEY, cron_id TEXT NOT NULL, trigger_id TEXT NOT NULL DEFAULT '', run_id TEXT NOT NULL,
 payload_json TEXT NOT NULL, validation_state TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cron_runs (
 trigger_key TEXT PRIMARY KEY, cron_id TEXT NOT NULL, trigger_id TEXT NOT NULL,
 status TEXT NOT NULL, learning_episode_id TEXT, result_json TEXT,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
"""

class SQLiteStore:
    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as conn:
            conn.executescript(_SCHEMA)
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(learning_episodes)").fetchall()}
            if "trigger_id" not in columns:
                conn.execute("ALTER TABLE learning_episodes ADD COLUMN trigger_id TEXT NOT NULL DEFAULT ''")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_learning_cron_trigger ON learning_episodes(cron_id,trigger_id)")
            conn.commit()

    def connect(self) -> sqlite3.Connection:
        conn=sqlite3.connect(self.path, timeout=10.0)
        conn.row_factory=sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=10000")
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        conn=self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback(); raise
        finally:
            conn.close()

    def save_runtime_state(self, data: dict[str, Any], *, conn=None) -> None:
        import json
        own=conn is None
        c=conn or self.connect()
        try:
            c.execute("INSERT INTO runtime_state(key,value_json) VALUES('global',?) ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json", (json.dumps(data,ensure_ascii=False),))
            if own: c.commit()
        finally:
            if own: c.close()

    def load_runtime_state(self) -> dict[str, Any] | None:
        import json
        with closing(self.connect()) as conn:
            row=conn.execute("SELECT value_json FROM runtime_state WHERE key='global'").fetchone()
        return json.loads(row[0]) if row else None

    def save_checkpoint(self, checkpoint_id: str, created_at: str, payload: dict[str, Any]) -> None:
        import json
        with self.transaction() as conn:
            conn.execute("INSERT INTO checkpoints(checkpoint_id,created_at,payload_json) VALUES(?,?,?)", (checkpoint_id,created_at,json.dumps(payload,ensure_ascii=False)))

    def latest_checkpoint(self) -> dict[str, Any] | None:
        import json
        with closing(self.connect()) as conn:
            row=conn.execute("SELECT * FROM checkpoints ORDER BY created_at DESC, checkpoint_id DESC LIMIT 1").fetchone()
        if not row: return None
        return {"checkpoint_id":row["checkpoint_id"],"created_at":row["created_at"],**json.loads(row["payload_json"])}
