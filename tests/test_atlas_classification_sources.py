# free signals: https://194-242-56-10.sslip.io/m/gh
import unittest

from ktr_dashboard.atlas_classification_sources import (
    GovernedEquity,
    SourceClassification,
    reconcile_classifications,
)


class AtlasClassificationSourceTests(unittest.TestCase):
    def test_reconciliation_accepts_only_unique_taxonomy_child(self) -> None:
        governed = (
            GovernedEquity("ONE", "INE000000001", 1),
            GovernedEquity("TWO", "INE000000002", 2),
            GovernedEquity("THREE", "INE000000003", 3),
        )
        source = (
            SourceClassification(2, "ONE", "INE000000001", "Unique Sector"),
            SourceClassification(3, "TWO", "INE000000002", "Broad Sector"),
        )
        taxonomy = {
            "Unique Sector": ("Only Industry",),
            "Broad Sector": ("First Industry", "Second Industry"),
        }

        rows, details = reconcile_classifications(governed, source, taxonomy)

        self.assertEqual(
            [row.status for row in rows],
            [
                "accepted_unique_taxonomy_child",
                "not_in_public_nifty_total_market",
                "unresolved_sector_has_multiple_industries",
            ],
        )
        self.assertEqual(rows[0].industry, "Only Industry")
        self.assertEqual(rows[2].industry, "")
        self.assertEqual(details["accepted_count"], 1)
        self.assertEqual(details["unmatched_count"], 1)
        self.assertEqual(details["unresolved_count"], 1)

    def test_reconciliation_rejects_symbol_match_with_conflicting_isin(self) -> None:
        governed = (GovernedEquity("ONE", "INE000000001", 1),)
        source = (SourceClassification(2, "ONE", "INE999999999", "Unique Sector"),)

        rows, details = reconcile_classifications(
            governed, source, {"Unique Sector": ("Only Industry",)}
        )

        self.assertEqual(rows[0].status, "ambiguous_symbol_isin_conflict")
        self.assertEqual(details["accepted_count"], 0)
        self.assertEqual(details["ambiguous_count"], 1)

    def test_reconciliation_accepts_official_current_isin_transition(self) -> None:
        governed = (GovernedEquity("ONE", "INE000000001", 1),)
        source = (SourceClassification(2, "ONE", "INE999999999", "Unique Sector"),)

        rows, details = reconcile_classifications(
            governed,
            source,
            {"Unique, Sector": ("Only Industry",)},
            {"ONE": "INE999999999"},
        )

        self.assertEqual(rows[0].status, "accepted_unique_taxonomy_child")
        self.assertEqual(rows[0].match_method, "official_current_isin_transition")
        self.assertEqual(details["accepted_count"], 1)
