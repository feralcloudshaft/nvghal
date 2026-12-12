# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ktr_dashboard.production_readiness import build_production_readiness_snapshot, fixture_production_readiness


class ProductionReadinessTests(unittest.TestCase):
    def test_governed_current_operation_has_four_complete_and_six_blocked_gates(self) -> None:
        snapshot = build_production_readiness_snapshot(
            data_readiness={
                "acceptance": {"accepted": True},
                "coverage": {"stale_before_latest_session_count": 136},
                "provider_quarantines": ["IDEA", "KIRLPNU", "PARAMPARA", "TDPOWERSYS"],
                "stale_series_exclusion_control": {"status": "valid"},
            },
            evidence_review={
                "eod_reconciliation": {"status": "reconciliation_governed_exception"},
                "corporate_actions": {"status": "operational_raw_price_scope_approved"},
                "provider_exceptions": {"status": "approved_current_session_exclusions"},
            },
        )
        self.assertEqual(snapshot["status"], "not_release_ready")
        self.assertEqual(snapshot["summary"]["total"], 10)
        self.assertEqual(snapshot["summary"]["complete"], 4)
        self.assertEqual(snapshot["summary"]["remaining"], 6)
        self.assertEqual(
            snapshot["summary"]["remaining_by_dependency"],
            {"external_data": 2, "operational_validation": 2, "internal_build": 2},
        )
        self.assertEqual(snapshot["profiles"]["current_operation"]["status"], "blocked")
        self.assertEqual(snapshot["profiles"]["historical_promotion"]["status"], "blocked")
        self.assertEqual(snapshot["controls"]["release_approval"], "disabled")

    def test_current_operation_profile_can_be_ready_without_historical_promotion(self) -> None:
        snapshot = build_production_readiness_snapshot(
            data_readiness={
                "acceptance": {"accepted": True},
                "coverage": {"stale_before_latest_session_count": 0},
                "provider_quarantines": [],
                "stale_series_exclusion_control": {"status": "valid"},
            },
            evidence_review={
                "eod_reconciliation": {"status": "reconciliation_complete_no_material_discrepancies"},
                "corporate_actions": {"status": "operational_raw_price_scope_approved"},
                "provider_exceptions": {"status": "approved_current_session_exclusions"},
            },
            operations={
                "restore_drill": {"status": "passed"},
                "health_probe": {"status": "passed"},
                "notification_delivery": {"status": "not_available"},
            },
        )
        self.assertEqual(snapshot["status"], "not_release_ready")
        self.assertEqual(snapshot["profiles"]["current_operation"]["status"], "ready")
        self.assertEqual(snapshot["profiles"]["current_operation"]["notification_status"], "disabled_until_explicit_test")
        self.assertEqual(snapshot["profiles"]["historical_promotion"]["status"], "blocked")

    def test_fixture_mode_cannot_claim_production_readiness(self) -> None:
        self.assertEqual(fixture_production_readiness()["status"], "fixture_unavailable")


if __name__ == "__main__":
    unittest.main()
