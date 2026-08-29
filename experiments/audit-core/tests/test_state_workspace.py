from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hermes_omega_audit_core.state import GlobalState
from hermes_omega_audit_core.workspace import WorkspaceStore


class StateWorkspaceTests(unittest.TestCase):
    def test_global_state_round_trips_through_atomic_workspace_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = WorkspaceStore(Path(tmp))
            state = GlobalState(
                run_id="run-001",
                architecture_version="HOREE-002",
                active_objective="audit evidence",
                current_phase="INVENTORY",
            )

            workspace.write_json("runs/run-001/state.json", state.to_dict())
            restored = workspace.read_json("runs/run-001/state.json")

            self.assertEqual(restored["run_id"], "run-001")
            self.assertEqual(restored["facts"], [])
            self.assertEqual(restored["uncertainties"], [])
            self.assertEqual(restored["last_checkpoint"], None)


if __name__ == "__main__":
    unittest.main()
