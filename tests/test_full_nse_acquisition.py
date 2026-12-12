import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ktr_dashboard.full_nse_acquisition import build_full_nse_acquisition_plan
from ktr_dashboard.market import Segment
from ktr_dashboard.universe import InstrumentRecord


def record(symbol: str, *, active: bool = True, suspended: bool = False) -> InstrumentRecord:
    return InstrumentRecord(
        symbol=symbol,
        security_id=f"NSE_EQ|{symbol}",
        segment=Segment.CASH,
        market_cap_cr=Decimal("0"),
        sector="Unknown",
        industry="Unknown",
        active=active,
        suspended=suspended,
    )


class FullNseAcquisitionPlanTests(unittest.TestCase):
    def test_uses_every_active_non_suspended_stock_in_deterministic_batches(self):
        plan = build_full_nse_acquisition_plan(
            (record("ZETA"), record("ALPHA"), record("SUSP", suspended=True), record("OLD", active=False)),
            as_of=date(2026, 8, 21),
            batch_size=1,
        )
        self.assertEqual(plan.canonical_count, 4)
        self.assertEqual(plan.requested_symbols, ("ALPHA", "ZETA"))
        self.assertEqual(plan.excluded_suspended_symbols, ("SUSP",))
        self.assertEqual(plan.excluded_inactive_symbols, ("OLD",))
        self.assertEqual([batch.file_name for batch in plan.batches], ["batch-001.txt", "batch-002.txt"])
        self.assertEqual(plan.to_dict()["controls"]["index_membership_filter"], "disabled")

    def test_rejects_invalid_batch_size_and_duplicate_symbols(self):
        with self.assertRaisesRegex(ValueError, "batch_size"):
            build_full_nse_acquisition_plan((record("A"),), as_of=date.today(), batch_size=0)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            build_full_nse_acquisition_plan((record("A"), record("A")), as_of=date.today())

    def test_quarantine_preserves_universe_but_removes_provider_fetch(self):
        plan = build_full_nse_acquisition_plan(
            (record("ALPHA"), record("IDEA")),
            as_of=date(2026, 8, 22),
            provider_quarantine_symbols=("IDEA",),
        )
        self.assertEqual(plan.canonical_count, 2)
        self.assertEqual(plan.requested_symbols, ("ALPHA",))
        self.assertEqual(plan.quarantined_provider_symbols, ("IDEA",))
        with self.assertRaisesRegex(ValueError, "non-canonical"):
            build_full_nse_acquisition_plan(
                (record("ALPHA"),),
                as_of=date(2026, 8, 22),
                provider_quarantine_symbols=("MISSING",),
            )


if __name__ == "__main__":
    unittest.main()
