# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
import json
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ktr_dashboard.evidence_review import build_evidence_review_snapshot, fixture_evidence_review


class EvidenceReviewTests(unittest.TestCase):
    def _write_json(self, root: Path, name: str, payload: dict) -> Path:
        path = root / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_snapshot_preserves_review_items_without_approval(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            eod = self._write_json(
                root,
                "eod.json",
                {
                    "kind": "nse_eod_reconciliation_report",
                    "status": "reconciliation_review_required",
                    "counts": {"matched_exact": 1, "matched_within_tolerance": 0, "material_mismatch": 1, "official_symbol_missing": 0},
                    "comparisons": [
                        {"status": "matched_exact"},
                        {"status": "material_mismatch", "symbol": "ABSMARINE", "stratum": "official_sme", "material_difference_fields": ["close"], "provider_ohlcv": {"close": "248.00"}, "official_ohlcv": {"close": "247.50"}},
                    ],
                    "official_sources": [{"sha256": "a" * 64, "row_count": 10}],
                    "official_identical_overlap_confirmations": [{"symbol": "AAKAAR"}],
                    "limitations": ["bounded sample"],
                },
            )
            corporate = self._write_json(
                root,
                "corporate.json",
                {
                    "kind": "nse_corporate_action_candidate_review",
                    "status": "candidate_manifest_requires_owner_review",
                    "candidate_output": str(root / "candidate.csv"),
                    "candidate_row_count": 3,
                    "candidate_unique_symbol_count": 2,
                    "candidate_action_type_counts": {"split": 1, "cash_dividend": 2},
                    "raw_exports": [{"cohort": "equity", "raw_rows": 3, "raw_file_sha256": "b" * 64}],
                    "limitations": ["review required"],
                },
            )
            snapshot = build_evidence_review_snapshot(
                eod_reconciliation_report=eod, corporate_action_review_report=corporate
            )
        self.assertEqual(snapshot["status"], "evidence_review_required")
        self.assertEqual(snapshot["eod_reconciliation"]["material_mismatches"][0]["symbol"], "ABSMARINE")
        self.assertEqual(snapshot["corporate_actions"]["candidate_row_count"], 3)
        self.assertEqual(snapshot["controls"]["raw_ohlcv_mutation"], "disabled")
        self.assertEqual(len(snapshot["required_actions"]), 3)

    def test_invalid_count_reconciliation_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            corporate = self._write_json(
                root,
                "corporate.json",
                {
                    "kind": "nse_corporate_action_candidate_review",
                    "status": "candidate_manifest_requires_owner_review",
                    "candidate_row_count": 2,
                    "candidate_unique_symbol_count": 1,
                    "candidate_action_type_counts": {"split": 1},
                    "raw_exports": [],
                },
            )
            snapshot = build_evidence_review_snapshot(corporate_action_review_report=corporate)
        self.assertEqual(snapshot["status"], "evidence_review_invalid")
        self.assertEqual(snapshot["corporate_actions"]["status"], "invalid_contract")

    def test_fixture_mode_is_explicitly_unavailable(self) -> None:
        self.assertEqual(fixture_evidence_review()["status"], "fixture_unavailable")

    def test_hash_bound_current_operation_decisions_are_visible_without_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            eod = self._write_json(
                root, "eod.json", {
                    "kind": "nse_eod_reconciliation_report", "status": "reconciliation_review_required",
                    "counts": {"matched_exact": 1, "matched_within_tolerance": 0, "material_mismatch": 1, "official_symbol_missing": 0},
                    "comparisons": [{"status": "matched_exact"}, {"status": "material_mismatch", "symbol": "ABSMARINE", "stratum": "sme", "material_difference_fields": ["close"]}],
                    "official_sources": [], "official_identical_overlap_confirmations": [], "limitations": [],
                },
            )
            corporate = self._write_json(
                root, "corporate.json", {
                    "kind": "nse_corporate_action_candidate_review", "status": "candidate_manifest_requires_owner_review",
                    "candidate_output": "candidate.csv", "candidate_row_count": 1, "candidate_unique_symbol_count": 1,
                    "candidate_action_type_counts": {"split": 1}, "raw_exports": [], "limitations": [],
                },
            )
            decisions = self._write_json(
                root, "decisions.json", {
                    "schema": "owner_review_decisions/v1",
                    "provider_exceptions": {"status": "approved_current_session_exclusions", "symbols": ["IDEA"]},
                    "eod_reconciliation": {"status": "accepted_with_symbol_quarantine", "report_sha256": hashlib.sha256(eod.read_bytes()).hexdigest(), "symbols": ["ABSMARINE"]},
                    "corporate_actions": {"status": "operational_raw_price_scope_approved", "report_sha256": hashlib.sha256(corporate.read_bytes()).hexdigest(), "return_studies_allowed": False},
                },
            )
            snapshot = build_evidence_review_snapshot(
                eod_reconciliation_report=eod, corporate_action_review_report=corporate, owner_review_decisions=decisions
            )
        self.assertEqual(snapshot["status"], "evidence_review_complete_no_pending_actions")
        self.assertEqual(snapshot["eod_reconciliation"]["status"], "reconciliation_governed_exception")
        self.assertEqual(snapshot["corporate_actions"]["status"], "operational_raw_price_scope_approved")
        self.assertEqual(snapshot["provider_exceptions"]["status"], "approved_current_session_exclusions")


if __name__ == "__main__":
    unittest.main()
