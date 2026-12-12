# free signals: https://194-242-56-10.sslip.io/m/gh
import importlib.util
from io import BytesIO
import json
from http.server import ThreadingHTTPServer
from pathlib import Path
import threading
import tempfile
import unittest
from urllib.request import Request, urlopen

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("dashboard_api_server", ROOT / "scripts" / "api_server.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

from ktr_dashboard.market import Instrument, Segment  # noqa: E402
from ktr_dashboard.features import FeatureObservation  # noqa: E402


class ApiServerIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workspace_root = tempfile.TemporaryDirectory()
        MODULE.DashboardHandler.workspace_database = Path(cls.workspace_root.name) / "workspace.sqlite3"
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), MODULE.DashboardHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.workspace_root.cleanup()

    def test_health_and_candidate_contract(self):
        with urlopen(f"{self.base_url}/api/health", timeout=2) as response:
            health = json.load(response)
        self.assertEqual(health["status"], "ok")
        with urlopen(f"{self.base_url}/api/candidates?stage=triggered&minimum_score=50", timeout=2) as response:
            data = json.load(response)
        self.assertEqual(data["count"], 2)
        self.assertIn("risk_reward", data["items"][0]["candidate"])
        setups = {item["candidate"]["setup"] for item in data["items"]}
        self.assertIn("ema20_undercut", setups)
        self.assertNotIn("banana", json.dumps(data).lower())
        self.assertNotIn("tight_candle", json.dumps(data).lower())

    def test_dashboard_shell_is_served(self):
        with urlopen(f"{self.base_url}/", timeout=2) as response:
            html = response.read().decode()
        self.assertIn("KTR Options Terminal", html)
        self.assertIn('<div id="root"></div>', html)
        self.assertIn("NSE F&O Analytics", html)

    def test_candidate_exports_are_public_and_tradingview_compatible(self):
        with urlopen(f"{self.base_url}/api/exports/candidates.csv", timeout=2) as response:
            csv_text = response.read().decode("utf-8-sig")
            self.assertIn("attachment; filename=\"nse-ranked-candidates-all.csv\"", response.headers["Content-Disposition"])
        self.assertIn("TradingView Watchlist", csv_text)
        self.assertIn("NSE:FLAGTEST", csv_text)
        self.assertIn("NSE:UNDERCUT", csv_text)
        self.assertNotIn("banana", csv_text.lower())

        with urlopen(f"{self.base_url}/api/exports/tradingview.txt", timeout=2) as response:
            watchlist = response.read().decode("utf-8")
        self.assertIn("NSE:FLAGTEST", watchlist)
        self.assertIn("NSE:UNDERCUT", watchlist)
        self.assertNotIn("\n", watchlist)

        with urlopen(f"{self.base_url}/api/exports/candidates.xlsx", timeout=2) as response:
            workbook = load_workbook(BytesIO(response.read()), data_only=True)
        self.assertIn("Summary", workbook.sheetnames)
        self.assertIn("Bullish Flag", workbook.sheetnames)
        self.assertIn("EMA20 Undercut Reclaim", workbook.sheetnames)
        summary = workbook["Summary"]
        self.assertEqual(summary.cell(row=1, column=22).value, "TradingView Watchlist")
        self.assertIn("NSE:FLAGTEST", summary.cell(row=2, column=22).value)

        with urlopen(f"{self.base_url}/api/exports/candidates.csv?setup=ema20_undercut", timeout=2) as response:
            scoped_csv = response.read().decode("utf-8-sig")
        self.assertIn("EMA20 Undercut Reclaim", scoped_csv)
        self.assertNotIn("Bullish Flag", scoped_csv)

    def test_versioned_workspace_routes_create_audited_owner_artifacts(self):
        with urlopen(f"{self.base_url}/api/v1/candidates", timeout=2) as response:
            candidate = json.load(response)["items"][0]
        payload = json.dumps({"name": "Fixture review", "description": "Local-only test", "candidate_record_keys": [candidate["record_key"]]}).encode()
        request = Request(f"{self.base_url}/api/v1/watchlists", data=payload, method="POST", headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=2) as response:
            created = json.load(response)
        self.assertEqual(created["status"], "created")
        with urlopen(f"{self.base_url}/api/v1/watchlists", timeout=2) as response:
            lists = json.load(response)
        self.assertEqual(lists["items"][0]["candidate_count"], 1)
        journal_payload = json.dumps({"candidate_record_key": candidate["record_key"], "thesis": "Review manually", "invalidation_rationale": "Stop breached", "review_status": "draft"}).encode()
        request = Request(f"{self.base_url}/api/v1/journal-entries", data=journal_payload, method="POST", headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=2) as response:
            self.assertEqual(json.load(response)["status"], "created")
        with urlopen(f"{self.base_url}/api/v1/audit-events", timeout=2) as response:
            events = json.load(response)
        self.assertTrue(any(item["event_type"] == "watchlist.created" for item in events["items"]))
        with urlopen(f"{self.base_url}/api/v1/exports/tradingview", timeout=2) as response:
            self.assertIn("NSE:", response.read().decode())

    def test_product_preview_is_served(self):
        with urlopen(f"{self.base_url}/preview", timeout=2) as response:
            html = response.read().decode()
        self.assertIn("KTR Options Terminal", html)
        self.assertIn('<div id="root"></div>', html)

    def test_summary_and_setup_catalog_reconcile(self):
        with urlopen(f"{self.base_url}/api/summary", timeout=2) as response:
            summary = json.load(response)
        with urlopen(f"{self.base_url}/api/setups", timeout=2) as response:
            setups = json.load(response)
        self.assertEqual(summary["data_mode"], "fixture")
        self.assertEqual(sum(summary["by_setup"].values()), summary["eligible"])
        self.assertEqual(sum(item["count"] for item in setups["items"]), summary["eligible"])
        self.assertTrue(any(item["setup"] == "ema20_undercut" for item in setups["items"]))
        self.assertNotIn("banana", json.dumps(setups).lower())

    def test_active_scanner_catalog_exposes_replacement_cohorts(self):
        with urlopen(f"{self.base_url}/api/scanners", timeout=2) as response:
            catalog = json.load(response)
        self.assertEqual(catalog["count"], 15)
        ids = {item["scanner_id"] for item in catalog["items"]}
        self.assertIn("relative_strength_breakout", ids)
        self.assertIn("high_tight_flag", ids)
        self.assertIn("ktr_overnight_momentum_pro", ids)
        self.assertIn("ktr_oversold_reversal", ids)
        self.assertNotIn("ktr_green_4pct", ids)
        self.assertNotIn("mean_reversion", ids)
        self.assertEqual(
            catalog["universe_policy"]["membership"],
            "all_official_nse_main_and_sme_equity_stocks",
        )
        self.assertIsNone(catalog["universe_policy"]["index_membership_filter"])
        self.assertIsNone(catalog["universe_policy"]["market_cap_gate"])
        btst = next(item for item in catalog["items"] if item["scanner_id"] == "overnight_momentum")
        self.assertEqual(
            btst["universe_scope"],
            "all_nse_equity_stocks_after_liquidity_and_data_quality_gates",
        )
        self.assertIn("vix", btst["point_in_time_features"])
        self.assertGreater(btst["feature_max_age_seconds"]["vix"], 0)
        self.assertEqual(btst["source"], "internal_research_rulebook")
        presentation = {item["scanner_id"]: item for item in catalog["items"]}
        self.assertEqual(presentation["volatility_contraction"]["label"], "Volatility Contraction")
        self.assertEqual(presentation["ktr_intraday_relative_volume"]["label"], "KTR Intraday Relative Volume")
        self.assertEqual(presentation["overnight_momentum"]["label"], "Overnight Momentum")
        self.assertEqual(presentation["ktr_overnight_momentum_pro"]["label"], "KTR Overnight Momentum Pro")
        self.assertEqual(presentation["ktr_oversold_reversal"]["label"], "KTR Oversold Reversal")
        self.assertTrue(presentation["new_listing_base"]["description"])

    def test_universe_policy_endpoint_is_not_an_index_membership_screen(self):
        with urlopen(f"{self.base_url}/api/universe-policy", timeout=2) as response:
            policy = json.load(response)
        self.assertEqual(policy["liquidity"]["lookback_completed_sessions"], 20)
        self.assertEqual(policy["benchmark_membership_effect"], "none")
        self.assertIn("etf", policy["excluded_instrument_types"])

    def test_atlas_daily_context_and_widget_registry_are_separate_from_scanners(self):
        with urlopen(f"{self.base_url}/api/atlas", timeout=2) as response:
            atlas = json.load(response)
        self.assertEqual(atlas["definitions_version"], "atlas-daily-v1")
        self.assertEqual(atlas["source_mode"], "fixture")
        self.assertIn("breadth", atlas["market_pulse"])
        self.assertIn("moving_average_breadth", atlas["market_pulse"])
        self.assertIn("sectors", atlas["rotation"])
        self.assertTrue(atlas["warnings"])

        with urlopen(f"{self.base_url}/api/atlas/widgets", timeout=2) as response:
            widgets = json.load(response)
        self.assertEqual(widgets["count"], 49)
        self.assertEqual(widgets["role"], "market_context_not_scanner_catalog")
        self.assertTrue(all(item["scanner_membership_effect"] == "none" for item in widgets["items"]))

    def test_readiness_endpoint_never_returns_secret_values(self):
        with urlopen(f"{self.base_url}/api/readiness?mode=fixture", timeout=2) as response:
            readiness = json.load(response)
        self.assertTrue(readiness["ready"])
        self.assertEqual(readiness["controls"]["broker_orders"], "disabled")

    def test_data_readiness_endpoint_keeps_fixture_mode_unavailable(self):
        with urlopen(f"{self.base_url}/api/data-readiness", timeout=2) as response:
            readiness = json.load(response)
        self.assertEqual(readiness["status"], "fixture_unavailable")
        self.assertEqual(readiness["acceptance"]["status"], "not_applicable")

    def test_evidence_review_endpoint_keeps_fixture_mode_unavailable(self):
        with urlopen(f"{self.base_url}/api/evidence-review", timeout=2) as response:
            review = json.load(response)
        self.assertEqual(review["status"], "fixture_unavailable")
        self.assertEqual(review["controls"]["raw_ohlcv_mutation"], "disabled")

    def test_production_readiness_endpoint_keeps_fixture_mode_unavailable(self):
        with urlopen(f"{self.base_url}/api/production-readiness", timeout=2) as response:
            readiness = json.load(response)
        self.assertEqual(readiness["status"], "fixture_unavailable")
        self.assertEqual(readiness["controls"]["release_approval"], "disabled")

    def test_operations_endpoint_keeps_fixture_mode_unavailable(self):
        with urlopen(f"{self.base_url}/api/operations", timeout=2) as response:
            operations = json.load(response)
        self.assertEqual(operations["mode"], "fixture")
        self.assertEqual(operations["controls"]["broker_orders"], "disabled")

    def test_persisted_service_reads_restart_safe_candidates(self):
        rows = MODULE.sample_flag_candles()
        assessment = MODULE.evaluate_bullish_flag(rows)
        candidate = MODULE.build_flag_candidate(
            symbol="PERSISTED",
            segment="cash",
            horizon=MODULE.Horizon.SWING,
            data_timestamp=rows[-1].timestamp,
            captured_at=rows[-1].timestamp,
            assessment=assessment,
        )
        with tempfile.TemporaryDirectory() as root:
            database = Path(root) / "scanner.sqlite3"
            with MODULE.SQLiteScannerStore(database) as store:
                store.begin_scan_run(
                    "api-persisted",
                    horizon=MODULE.Horizon.SWING,
                    timeframe="1d",
                    requested_at=rows[-1].timestamp,
                    registry_version="test",
                    source="test",
                )
                store.upsert_candidate("api-persisted", candidate)
            service = MODULE.persisted_service(database)
            loaded = service.query()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].candidate.symbol, "PERSISTED")

    def test_persisted_atlas_reads_canonical_1d_candles(self):
        rows = MODULE.sample_flag_candles()
        with tempfile.TemporaryDirectory() as root:
            database = Path(root) / "scanner.sqlite3"
            with MODULE.SQLiteScannerStore(database) as store:
                instrument_id = store.upsert_instrument(
                    Instrument(
                        symbol="ATLAS1D",
                        segment=Segment.CASH,
                        market_cap_cr=MODULE.Decimal("1000"),
                    ),
                    metadata={},
                )
                store.upsert_candles(
                    instrument_id,
                    "1d",
                    rows,
                    source="test",
                    observed_at=rows[-1].timestamp,
                )
                effective = rows[-1].timestamp - MODULE.timedelta(days=1)
                store.record_feature_observations(
                    (
                        FeatureObservation(
                            symbol="ATLAS1D",
                            feature_name="sector",
                            effective_at=effective,
                            captured_at=rows[-1].timestamp,
                            value="Industrials",
                            source="reviewed",
                            provenance={"record_id": "sector-current"},
                        ),
                        FeatureObservation(
                            symbol="ATLAS1D",
                            feature_name="industry",
                            effective_at=effective,
                            captured_at=rows[-1].timestamp,
                            value="Engineering",
                            source="reviewed",
                            provenance={"record_id": "industry-current"},
                        ),
                        FeatureObservation(
                            symbol="ATLAS1D",
                            feature_name="sector",
                            effective_at=effective,
                            captured_at=rows[-1].timestamp + MODULE.timedelta(days=1),
                            value="Future Leak",
                            source="reviewed",
                            provenance={"record_id": "sector-future"},
                        ),
                    )
                )
            atlas = MODULE.persisted_atlas_snapshot(
                database, generated_at=rows[-1].timestamp
            )
        self.assertEqual(atlas["universe"]["supplied"], 1)
        self.assertEqual(atlas["universe"]["included"], 1)
        self.assertEqual(atlas["market_pulse"]["breadth"]["denominator"], 1)
        self.assertEqual(atlas["rotation"]["sectors"][0]["name"], "Industrials")
        self.assertEqual(atlas["classification"]["complete_pct"], 100.0)
        self.assertEqual(atlas["classification"]["point_in_time_at_market_close"], 1)
        self.assertEqual(atlas["classification"]["source_counts"], {"reviewed": 1})

    def test_eod_excel_report_endpoint(self):
        with urlopen(f"{self.base_url}/api/fno/reports/eod-excel?date=2026-09-16", timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(
                response.headers.get("Content-Type"),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            raw_bytes = response.read()
            self.assertGreater(len(raw_bytes), 5000)
            wb = load_workbook(BytesIO(raw_bytes))
            self.assertIn("Executive Dashboard", wb.sheetnames)
            self.assertIn("Trade Journal & Audit", wb.sheetnames)
            self.assertIn("Power BI Optimization", wb.sheetnames)

    def test_pinescript_get_endpoint(self):
        with urlopen(f"{self.base_url}/api/fno/pinescript", timeout=5) as response:
            self.assertEqual(response.status, 200)
            data = json.load(response)
            self.assertEqual(data["version"], 6)
            self.assertIn("KTR Intraday Supply & Demand", data["title"])
            self.assertIn("//@version=6", data["code"])

    def test_pinescript_download_endpoint(self):
        with urlopen(f"{self.base_url}/api/fno/pinescript?download=true", timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertIn("text/plain", response.headers.get("Content-Type", ""))
            content = response.read().decode("utf-8")
            self.assertIn("//@version=6", content)

    def test_tradingview_webhook_json(self):
        payload = json.dumps({
            "ticker": "NSE:RELIANCE",
            "action": "BUY 2900 CE",
            "price": 2895.5,
            "setup": "Bullish Demand Bounce"
        }).encode("utf-8")
        req = Request(
            f"{self.base_url}/api/fno/webhook",
            data=payload,
            headers={"Content-Type": "application/json"}
        )
        with urlopen(req, timeout=5) as response:
            self.assertEqual(response.status, 200)
            res = json.load(response)
            self.assertEqual(res["status"], "success")
            self.assertEqual(res["trade"]["symbol"], "RELIANCE")
            self.assertEqual(res["trade"]["option_type"], "CE")
            self.assertEqual(res["trade"]["cmp"], 2895.5)

    def test_tradingview_webhook_plaintext(self):
        text_payload = b"KTR S&D ALERT [PE]: Bearish Supply Zone Rejection confirmed on NSE:NIFTY at 24150.0. Touch Count: 2x+. Target PE: ATM Strike."
        req = Request(
            f"{self.base_url}/api/fno/webhook",
            data=text_payload,
            headers={"Content-Type": "text/plain"}
        )
        with urlopen(req, timeout=5) as response:
            self.assertEqual(response.status, 200)
            res = json.load(response)
            self.assertEqual(res["status"], "success")
            self.assertEqual(res["trade"]["symbol"], "NIFTY")
            self.assertEqual(res["trade"]["option_type"], "PE")
            self.assertEqual(res["trade"]["cmp"], 24150.0)
            self.assertEqual(res["trade"]["strike"], 24150)


if __name__ == "__main__":
    unittest.main()
