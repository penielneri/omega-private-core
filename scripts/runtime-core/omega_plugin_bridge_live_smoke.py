#!/usr/bin/env python3
"""Verify live hermes-omega plugin state projection into an Omega runtime."""

from __future__ import annotations

import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from omega.adapters.plugin_bridge import HermesOmegaPluginBridge  # noqa: E402
from omega.runtime import HERMESOmegaRuntime  # noqa: E402

SOURCE_DB = Path("${HERMES_HOME}/hermes-omega-plugin-state/runtime.sqlite3")
OUTPUT = ROOT / "artifacts/agent_reach_integration/HERMES_OMEGA_PLUGIN_BRIDGE_LIVE.json"
RAW_MARKERS = ("OMEGA_CONSOLIDATED_LIVE", "Panniantong", "agent-reach")


def main() -> int:
    if not SOURCE_DB.is_file() or SOURCE_DB.is_symlink():
        raise SystemExit(f"source DB unavailable or symlinked: {SOURCE_DB}")
    with closing(sqlite3.connect(f"file:{SOURCE_DB}?immutable=1", uri=True)) as connection:
        source_rows = connection.execute("SELECT count(*) FROM events").fetchone()[0]
    with tempfile.TemporaryDirectory(prefix="omega-live-bridge-") as tmp:
        runtime = HERMESOmegaRuntime(str(Path(tmp) / "omega.db"))
        runtime.boot()
        bridge = HermesOmegaPluginBridge(runtime)
        health = bridge.health()
        first = bridge.sync()
        second = bridge.sync()
        projected = runtime.events.query()
        serialized = json.dumps(projected, ensure_ascii=False)
        result = {
            "status": "PASS_LOCAL" if health.get("status") == "HEALTHY" and first.get("accepted", 0) > 0 and second.get("duplicates", 0) == first.get("accepted", 0) and not any(marker in serialized for marker in RAW_MARKERS) else "FAIL",
            "source_db": str(SOURCE_DB),
            "source_rows": source_rows,
            "health": health,
            "first_sync": first,
            "second_sync": second,
            "projected_event_count": len(projected),
            "metadata_only": first.get("metadata_only", False),
            "raw_marker_hits": [marker for marker in RAW_MARKERS if marker in serialized],
        }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "artifact": str(OUTPUT), "source_rows": source_rows, "accepted": first.get("accepted"), "duplicates": second.get("duplicates"), "raw_marker_hits": result["raw_marker_hits"]}, ensure_ascii=False))
    return 0 if result["status"] == "PASS_LOCAL" else 2


if __name__ == "__main__":
    raise SystemExit(main())
