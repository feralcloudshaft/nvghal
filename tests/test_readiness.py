# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
import unittest

from ktr_dashboard.readiness import assess_runtime_readiness


class RuntimeReadinessTests(unittest.TestCase):
    def test_fixture_mode_needs_no_credentials(self):
        report = assess_runtime_readiness(mode="fixture", environment={})
        self.assertTrue(report.ready)
        self.assertEqual(report.blockers, ())
        self.assertEqual(report.controls["broker_orders"], "disabled")

    def test_dhan_mode_names_missing_variables_without_values(self):
        report = assess_runtime_readiness(mode="dhan", environment={"DHAN_CLIENT_ID": "present"})
        self.assertFalse(report.ready)
        self.assertEqual(report.blockers, ("DHAN_ACCESS_TOKEN_not_configured",))
        self.assertNotIn("present", str(report.to_dict()))

    def test_dhan_mode_remains_compatible(self):
        report = assess_runtime_readiness(
            mode="dhan",
            environment={
                "DHAN_CLIENT_ID": "client-secret-value",
                "DHAN_ACCESS_TOKEN": "access-secret-value",
            },
        )
        self.assertTrue(report.ready)
        self.assertEqual(report.blockers, ())
        rendered = str(report.to_dict())
        self.assertNotIn("client-secret-value", rendered)
        self.assertNotIn("access-secret-value", rendered)

    def test_csv_mode_requires_reviewed_file_path(self):
        report = assess_runtime_readiness(mode="csv", environment={})
        self.assertIn("KTR_CANDLES_CSV_not_configured", report.blockers)

    def test_csv_mode_still_accepts_configured_path(self):
        report = assess_runtime_readiness(
            mode="csv",
            environment={"KTR_CANDLES_CSV": "data/input/nse_daily_ohlcv.csv"},
        )
        self.assertTrue(report.ready)

    def test_upstox_mode_requires_only_analytics_token(self):
        report = assess_runtime_readiness(
            mode="upstox",
            environment={"UPSTOX_ANALYTICS_TOKEN": "read-only-secret"},
        )
        self.assertTrue(report.ready)
        self.assertEqual(report.blockers, ())
        self.assertNotIn("read-only-secret", str(report.to_dict()))

    def test_upstox_mode_names_missing_token(self):
        report = assess_runtime_readiness(mode="upstox", environment={})
        self.assertFalse(report.ready)
        self.assertEqual(report.blockers, ("UPSTOX_ANALYTICS_TOKEN_not_configured",))

    def test_blank_required_values_are_not_configured(self):
        report = assess_runtime_readiness(
            mode="upstox",
            environment={"UPSTOX_ANALYTICS_TOKEN": "   "},
        )
        self.assertFalse(report.ready)

    def test_telegram_presence_is_optional_and_secret_safe(self):
        report = assess_runtime_readiness(
            mode="fixture",
            environment={
                "TELEGRAM_BOT_TOKEN": "telegram-secret",
                "TELEGRAM_CHAT_ID": "private-chat-id",
            },
        )
        self.assertTrue(report.ready)
        self.assertNotIn("telegram_not_configured", report.optional_gaps)
        self.assertEqual(report.controls["telegram_notifications"], "configured")
        rendered = str(report.to_dict())
        self.assertNotIn("telegram-secret", rendered)
        self.assertNotIn("private-chat-id", rendered)

    def test_partial_telegram_configuration_stays_disabled(self):
        report = assess_runtime_readiness(
            mode="fixture",
            environment={"TELEGRAM_BOT_TOKEN": "present"},
        )
        self.assertTrue(report.ready)
        self.assertIn("telegram_not_configured", report.optional_gaps)
        self.assertEqual(report.controls["telegram_notifications"], "disabled")

    def test_unknown_mode_lists_supported_modes(self):
        with self.assertRaisesRegex(ValueError, "upstox"):
            assess_runtime_readiness(mode="unknown", environment={})


if __name__ == "__main__":
    unittest.main()
