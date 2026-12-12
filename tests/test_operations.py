# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ktr_dashboard.operations import (
    HealthState,
    RuleRegistry,
    RuleStatus,
    RuleVersion,
    SourceHeartbeat,
    assess_system_health,
    build_backup_manifest,
    detect_schema_drift,
    verify_backup_manifest,
)


NOW = datetime(2026, 8, 14, 10, 0, tzinfo=timezone.utc)


class HealthTests(unittest.TestCase):
    def test_optional_stale_source_enters_degraded_mode(self):
        health = assess_system_health(
            (
                SourceHeartbeat("dhan", NOW, timedelta(hours=1), required=True),
                SourceHeartbeat("kensho", NOW - timedelta(days=2), timedelta(days=1), required=False),
            ),
            now=NOW,
        )
        self.assertEqual(health.state, HealthState.DEGRADED)
        self.assertIn("kensho:stale", health.reasons)

    def test_required_missing_source_fails_health(self):
        health = assess_system_health((SourceHeartbeat("dhan", None, timedelta(hours=1), required=True),), now=NOW)
        self.assertEqual(health.state, HealthState.FAILED)

    def test_schema_drift_reports_missing_fields(self):
        self.assertEqual(detect_schema_drift({"open": 1}, ("open", "close", "volume")), ("missing:close", "missing:volume"))


class RuleLifecycleTests(unittest.TestCase):
    def test_shadow_rule_can_activate_then_retire(self):
        registry = RuleRegistry()
        registry.register(RuleVersion("flag", "v1", "research", RuleStatus.SHADOW, NOW, "initial fixture validation"))
        active = registry.transition("flag", "v1", RuleStatus.ACTIVE, changed_at=NOW, note="walk-forward gate passed")
        self.assertEqual(active.status, RuleStatus.ACTIVE)
        retired = registry.transition("flag", "v1", RuleStatus.RETIRED, changed_at=NOW, note="replaced by v2")
        self.assertEqual(retired.status, RuleStatus.RETIRED)
        with self.assertRaises(ValueError):
            registry.transition("flag", "v1", RuleStatus.ACTIVE, changed_at=NOW, note="invalid reactivation")


class BackupTests(unittest.TestCase):
    def test_manifest_detects_post_backup_change(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "snapshot.json"
            target.write_text("one", encoding="utf-8")
            manifest = build_backup_manifest((target,))
            self.assertEqual(verify_backup_manifest(manifest), ())
            target.write_text("two", encoding="utf-8")
            self.assertTrue(verify_backup_manifest(manifest)[0].startswith("checksum:"))


if __name__ == "__main__":
    unittest.main()
