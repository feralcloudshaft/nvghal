# free signals: https://194-242-56-10.sslip.io/m/gh
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import unittest

from ktr_dashboard.operational_runtime import (
    execute_backup_restore_drill,
    find_latest_passing_dashboard_health_probe,
    find_latest_valid_restore_drill_receipt,
    load_notification_delivery_receipt,
    load_restore_drill_receipt,
    record_dashboard_health_probe,
)


class OperationalRuntimeTests(unittest.TestCase):
    def test_backup_restore_receipt_is_bound_to_unchanged_database(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = root / "source.sqlite3"
            connection = sqlite3.connect(database)
            connection.execute("CREATE TABLE instruments (symbol TEXT)")
            connection.execute("INSERT INTO instruments VALUES ('TEST')")
            connection.commit()
            connection.close()
            receipt_path = root / "receipt.json"
            execute_backup_restore_drill(
                database=database,
                backup_directory=root / "backups",
                receipt_output=receipt_path,
                run_id="test-001",
                performed_at=datetime(2026, 8, 22, tzinfo=timezone.utc),
            )
            verified = load_restore_drill_receipt(receipt_path, database=database)
            self.assertEqual(verified["status"], "passed")
            self.assertEqual(verified["run_id"], "test-001")
            connection = sqlite3.connect(database)
            connection.execute("INSERT INTO instruments VALUES ('CHANGED')")
            connection.commit()
            connection.close()
            self.assertEqual(load_restore_drill_receipt(receipt_path, database=database)["status"], "stale_or_invalid")

    def test_notification_receipt_needs_actual_provider_reference(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "notification.json"
            path.write_text('{"schema":"notification_delivery_test/v1","status":"sent"}', encoding="utf-8")
            self.assertEqual(load_notification_delivery_receipt(path)["status"], "not_sent")

    def test_receipt_discovery_selects_only_the_newest_passing_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = root / "source.sqlite3"
            connection = sqlite3.connect(database)
            connection.execute("CREATE TABLE instruments (symbol TEXT)")
            connection.commit()
            connection.close()
            operations = root / "operations"
            first = operations / "restore-drill-first.json"
            second = operations / "restore-drill-second.json"
            execute_backup_restore_drill(
                database=database,
                backup_directory=root / "backups",
                receipt_output=first,
                run_id="first",
                performed_at=datetime(2026, 8, 22, tzinfo=timezone.utc),
            )
            execute_backup_restore_drill(
                database=database,
                backup_directory=root / "backups",
                receipt_output=second,
                run_id="second",
                performed_at=datetime(2026, 8, 23, tzinfo=timezone.utc),
            )
            os.utime(first, (1, 1))
            os.utime(second, (2, 2))
            health = operations / "dashboard-health-probe-second.json"
            health.write_text(
                '{"schema":"dashboard_health_probe/v1","status":"passed","data_mode":"persistent","execution":"manual_only"}',
                encoding="utf-8",
            )
            self.assertEqual(
                find_latest_valid_restore_drill_receipt(operations, database=database), second
            )
            self.assertEqual(find_latest_passing_dashboard_health_probe(operations), health)

    def test_localhost_health_probe_requires_persistent_manual_only_response(self) -> None:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                payload = b'{"status":"ok","data_mode":"persistent","execution":"manual_only"}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *_args):
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as temporary:
                receipt = record_dashboard_health_probe(
                    base_url=f"http://127.0.0.1:{server.server_port}",
                    receipt_output=Path(temporary) / "health.json",
                )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
        self.assertEqual(receipt["status"], "passed")


if __name__ == "__main__":
    unittest.main()
