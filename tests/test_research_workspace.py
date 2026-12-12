import tempfile
import unittest
from pathlib import Path

from ktr_dashboard.research_workspace import ResearchWorkspaceStore, WorkspaceValidationError


class ResearchWorkspaceStoreTests(unittest.TestCase):
    def test_watchlist_journal_and_audit_are_separate_and_auditable(self):
        with tempfile.TemporaryDirectory() as root:
            database = Path(root) / "workspace.sqlite3"
            with ResearchWorkspaceStore(database) as store:
                watchlist = store.create_watchlist(
                    name="Daily review",
                    description="Completed-bar candidates only",
                    candidates=({"candidate_key": "ABC:bullish_flag:2026-08-21T00:00:00+00:00", "symbol": "ABC", "exchange": "NSE", "scanner_id": "bullish_flag", "rule_version": "v1", "data_timestamp": "2026-08-21T00:00:00+00:00"},),
                    correlation_id="test-request",
                )
                journal = store.create_journal_entry(
                    candidate={"candidate_key": "ABC:bullish_flag:2026-08-21T00:00:00+00:00", "symbol": "ABC", "exchange": "NSE", "scanner_id": "bullish_flag"},
                    thesis="Breakout requires manual review.",
                    invalidation_rationale="Close below the defined stop.",
                    review_status="draft",
                    correlation_id="test-request",
                )
                export_id = store.record_export(export_type="xlsx", scope="all", candidate_count=1, snapshot_id="2026-08-21", correlation_id="test-request")
                self.assertEqual(store.list_watchlists()[0]["candidate_count"], 1)
                self.assertEqual(store.list_journal_entries()[0]["entry_id"], journal["entry_id"])
                events = store.recent_audit_events()
                self.assertEqual({event["event_type"] for event in events}, {"watchlist.created", "journal.created", "export.generated"})
                with self.assertRaises(Exception):
                    store.connection.execute("UPDATE audit_events SET event_type='changed' WHERE event_id=?", (export_id,))
                with self.assertRaises(Exception):
                    store.connection.execute("DELETE FROM journal_entries WHERE entry_id=?", (journal["entry_id"],))
            self.assertTrue(database.exists())

    def test_workspace_rejects_empty_or_unbounded_owner_input(self):
        with ResearchWorkspaceStore(":memory:") as store:
            with self.assertRaises(WorkspaceValidationError):
                store.create_watchlist(name="", description="", candidates=(), correlation_id="test")
            with self.assertRaises(WorkspaceValidationError):
                store.create_journal_entry(candidate=None, thesis="", invalidation_rationale="", review_status="draft", correlation_id="test")

