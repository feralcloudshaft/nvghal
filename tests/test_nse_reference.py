# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import unittest
from dataclasses import dataclass

from ktr_dashboard.nse_reference import (
    NseReferenceError,
    is_rights_entitlement,
    normalize_nse_security_csv,
    reconcile_provider_equities,
)


HEADER = "SYMBOL,NAME OF COMPANY,SERIES,DATE OF LISTING,PAID UP VALUE,MARKET LOT,ISIN NUMBER,FACE VALUE\n"


@dataclass(frozen=True)
class ProviderRow:
    symbol: str
    isin: str


class NseReferenceTests(unittest.TestCase):
    def test_normalizes_official_equity_shape(self):
        rows = normalize_nse_security_csv(
            HEADER + "RELIANCE,Reliance Industries Limited,EQ,29-NOV-1995,10,1,INE002A01018,10\n",
            board="main",
        )
        self.assertEqual(rows[0].symbol, "RELIANCE")
        self.assertEqual(rows[0].listing_date.isoformat(), "1995-11-29")
        self.assertEqual(rows[0].isin, "INE002A01018")

    def test_duplicate_symbol_is_rejected(self):
        row = "ABC,ABC Limited,EQ,01-JAN-2020,10,1,INE000A01001,10\n"
        with self.assertRaises(NseReferenceError):
                normalize_nse_security_csv(HEADER + row + row, board="main")

    def test_recognizes_only_explicit_rights_entitlement_convention(self):
        entitlement = normalize_nse_security_csv(
            HEADER + "ABC-RE,ABC Limited-RE,BE,01-JAN-2026,1,1,INE000A01001,10\n",
            board="main",
        )[0]
        ordinary = normalize_nse_security_csv(
            HEADER + "ABC-RE,ABC Limited,BE,01-JAN-2026,1,1,INE000A01001,10\n",
            board="main",
        )[0]
        self.assertTrue(is_rights_entitlement(entitlement))
        self.assertFalse(is_rights_entitlement(ordinary))

    def test_reconciliation_exposes_all_disagreements(self):
        nse = normalize_nse_security_csv(
            HEADER
            + "AAA,AAA Limited,EQ,01-JAN-2020,10,1,INE000A01001,10\n"
            + "BBB,BBB Limited,EQ,01-JAN-2020,10,1,INE000B01001,10\n",
            board="main",
        )
        report = reconcile_provider_equities(
            nse,
            (ProviderRow("AAA", "WRONG"), ProviderRow("CCC", "INE000C01001")),
        )
        self.assertEqual(report.missing_in_provider, ("BBB",))
        self.assertEqual(report.missing_in_nse, ("CCC",))
        self.assertEqual(report.isin_mismatches, ("AAA",))


if __name__ == "__main__":
    unittest.main()
