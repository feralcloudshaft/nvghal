import unittest

from ktr_dashboard.atlas_classification_multisource import (
    BseClassification,
    ScreenerMappings,
    TaxonomyEntry,
    reconcile_multisource_classifications,
)
from ktr_dashboard.atlas_classification_sources import GovernedEquity


def taxonomy(basic: str, sector: str = "Sector", industry: str = "Industry"):
    return TaxonomyEntry(
        "IN01",
        "Macro",
        "IN0101",
        sector,
        "IN010101",
        industry,
        "IN010101001",
        basic,
    )


class AtlasClassificationMultisourceTests(unittest.TestCase):
    def test_official_bse_label_overrides_secondary_conflict(self) -> None:
        governed = (GovernedEquity("ONE", "INE000000001", 1),)
        entries = (taxonomy("Official Basic"), taxonomy("Secondary Basic"))
        screener = ScreenerMappings({"ONE": "Secondary Basic"}, {}, 1, 0)
        bse = {"500001": BseClassification("500001", "Official Basic", "Q", "T", "raw")}

        rows = reconcile_multisource_classifications(
            governed, entries, screener, {"INE000000001": "500001"}, bse, {}
        )

        self.assertEqual(rows[0].status, "accepted_official_bse_over_secondary_conflict")
        self.assertEqual(rows[0].basic_industry, "Official Basic")
        self.assertEqual(rows[0].confidence, "high")

    def test_official_sector_conflict_is_rejected(self) -> None:
        governed = (GovernedEquity("ONE", "INE000000001", 1),)
        screener = ScreenerMappings({"ONE": "Basic"}, {}, 1, 0)

        rows = reconcile_multisource_classifications(
            governed,
            (taxonomy("Basic", sector="First Sector"),),
            screener,
            {},
            {},
            {"INE000000001": ("Second Sector",)},
        )

        self.assertEqual(rows[0].status, "ambiguous_official_sector_conflict")

    def test_current_bse_label_overrides_stale_nifty_sector_conflict(self) -> None:
        governed = (GovernedEquity("ONE", "INE000000001", 1),)
        entries = (taxonomy("Current Basic", sector="Current Sector"),)
        bse = {"500001": BseClassification("500001", "Current Basic", "Q", "T", "raw")}

        rows = reconcile_multisource_classifications(
            governed,
            entries,
            ScreenerMappings({}, {}, 0, 0),
            {"INE000000001": "500001"},
            bse,
            {"INE000000001": ("Old Sector",)},
        )

        self.assertEqual(rows[0].status, "accepted_official_bse_over_stale_nifty_conflict")
        self.assertEqual(rows[0].basic_industry, "Current Basic")

    def test_unique_industry_can_be_derived_from_official_sector(self) -> None:
        governed = (GovernedEquity("ONE", "INE000000001", 1),)

        rows = reconcile_multisource_classifications(
            governed,
            (taxonomy("Basic", sector="Only Sector", industry="Only Industry"),),
            ScreenerMappings({}, {}, 0, 0),
            {},
            {},
            {"INE000000001": ("Only Sector",)},
        )

        self.assertEqual(rows[0].status, "accepted_official_sector_unique_industry")
        self.assertEqual(rows[0].industry, "Only Industry")


if __name__ == "__main__":
    unittest.main()
