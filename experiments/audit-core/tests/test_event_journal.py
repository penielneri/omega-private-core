from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hermes_omega_audit_core.events import Event, EventJournal
from hermes_omega_audit_core.store import AuditStore


class EventJournalTests(unittest.TestCase):
    def test_duplicate_event_is_idempotent_and_replay_is_stable_after_reopen(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "audit.sqlite3"
            event = Event(
                event_id="evt-001",
                event_type="GAP_DETECTED",
                run_id="run-001",
                trace_id="trace-001",
                source="test",
                module_id="HERMES_018",
                timestamp="2026-08-22T00:00:00Z",
                payload={"gap_id": "GAP-001"},
                evidence_ids=("evidence-001",),
            )
            with AuditStore(db) as store:
                journal = EventJournal(store)
                self.assertTrue(journal.append(event))
                self.assertFalse(
                    journal.append(
                        Event(
                            **{
                                **event.to_dict(),
                                "payload": {"gap_id": "tampered"},
                                "evidence_ids": ("evidence-001",),
                            }
                        )
                    )
                )
                first_digest = journal.replay_digest()
                self.assertEqual(journal.replay()[0].payload["gap_id"], "GAP-001")

            with AuditStore(db) as reopened:
                replayed = EventJournal(reopened)
                self.assertEqual(replayed.replay_digest(), first_digest)
                self.assertEqual(len(replayed.replay()), 1)

    def test_replay_rejects_tampered_event_payload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with AuditStore(Path(tmp) / "audit.sqlite3") as store:
                journal = EventJournal(store)
                journal.append(
                    Event(
                        event_id="evt-001",
                        event_type="TOOL_RESULT",
                        run_id="run-001",
                        trace_id="trace-001",
                        source="test",
                        timestamp="2026-08-22T00:00:00Z",
                        payload={"result": "original"},
                    )
                )
                with store.connection:
                    store.connection.execute(
                        "UPDATE events SET payload_json = ? WHERE event_id = ?",
                        ('{"result":"tampered"}', "evt-001"),
                    )

                with self.assertRaises(ValueError):
                    journal.replay()


if __name__ == "__main__":
    unittest.main()
