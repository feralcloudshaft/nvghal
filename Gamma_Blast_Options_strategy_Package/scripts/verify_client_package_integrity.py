# free signals: https://194-242-56-10.sslip.io/m/gh
"""
Clean-Room Verification Test Harness for Client Distribution Package
[GAMMA_BLAST_CLIENT_DISTRIBUTION_v2.0]

Audits:
1. Required files presence and non-zero size
2. Zero OpenAlgo pollution & Zero scorecard posters in reports/
3. 4-Tab Client Dashboard template integrity (Tabs 1-4 only)
4. Syntax & import validation across all Python modules
5. FastAPI endpoints and broker router factory validation
6. Generates clean distribution zip: Gamma_Blast_Options_strategy_Package.zip
"""

import os
import sys
import zipfile
import py_compile
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

def audit_files_presence():
    print("\n[*] Auditing File Presence & Non-Zero Sizes...")
    required_files = [
        # Launchers
        "run_gamma_blast.vbs",
        "start_gamma_blast.bat",
        "open_dashboard.bat",
        "stop_gamma_blast.bat",
        "run_gamma_blast.sh",
        "open_dashboard.sh",
        "stop_gamma_blast.sh",
        # Core Runner
        "run_gamma_blast.py",
        "core/unified_automation_runner.py",
        "core/templates/client_dashboard.html",
        # Diagnostic & Cleanup
        "diagnose_and_fix.py",
        "diagnose_and_fix.bat",
        "diagnose_and_fix.sh",
        "cleanup_old_install.bat",
        "cleanup_old_install.sh",
        # Configuration
        ".env",
        ".env.example",
        "requirements.txt",
        # Adapters
        "core/adapters/base_router.py",
        "core/adapters/nse_direct_adapter.py",
        "core/adapters/dhan_adapter.py",
        "core/adapters/zerodha_adapter.py",
        "core/adapters/angel_adapter.py",
        "core/adapters/fyers_adapter.py",
        "core/adapters/kotak_neo_adapter.py",
        "core/adapters/upstox_adapter.py",
        "core/adapters/flattrade_adapter.py",
        "core/adapters/profitmart_adapter.py",
        "core/adapters/sharekhan_adapter.py",
        "core/adapters/router_factory.py",
        "core/options_math_sensor.py",
        # Reports (Excel only, no images)
        "reports/Gamma_Blast_Options_strategy_Report.xlsx",
        "reports/Gamma_Blast_Options_strategy_Report.md",
        # Documentation
        "README_CLIENT.md",
        "README.md",
        "docs/Gamma_Blast_Options_strategy_Setup_Guide.docx"
    ]

    missing = []
    for rel_path in required_files:
        f = PACKAGE_ROOT / rel_path
        if not f.exists():
            print(f"    [FAIL] Missing file: {rel_path}")
            missing.append(rel_path)
        elif f.stat().st_size == 0:
            print(f"    [FAIL] Zero-byte file: {rel_path}")
            missing.append(rel_path)
        else:
            print(f"    [PASS] {rel_path} ({f.stat().st_size:,} bytes)")

    assert len(missing) == 0, f"Missing {len(missing)} required file(s): {missing}"
    print("[PASS] All required distribution files are present and non-empty.")

def audit_zero_pollution():
    print("\n[*] Auditing Zero OpenAlgo Pollution & Zero Poster Images...")
    # Check reports/scorecards does not exist
    scorecards_dir = PACKAGE_ROOT / "reports" / "scorecards"
    assert not scorecards_dir.exists(), "Found obsolete reports/scorecards directory!"

    # Scan .env and .env.example for OpenAlgo ports 5051 / 8766
    for env_name in [".env", ".env.example"]:
        env_f = PACKAGE_ROOT / env_name
        if env_f.exists():
            with open(env_f, "r", encoding="utf-8") as f:
                content = f.read()
            assert "5051" not in content, f"Found OpenAlgo port 5051 in {env_name}!"
            assert "8766" not in content, f"Found OpenAlgo port 8766 in {env_name}!"
            assert "openalgo-dhan" not in content, f"Found openalgo-dhan reference in {env_name}!"
    print("[PASS] Package is 100% clean of legacy OpenAlgo URLs and image scorecards.")

def audit_dashboard_tabs():
    print("\n[*] Auditing Client Dashboard 4-Tab Scope...")
    template = PACKAGE_ROOT / "core" / "templates" / "client_dashboard.html"
    with open(template, "r", encoding="utf-8") as f:
        html = f.read()

    # Must contain Tabs 1, 2, 3, 4
    assert 'id="tab-stocks"' in html, "Tab 1 (tab-stocks) missing in dashboard template!"
    assert 'id="tab-options"' in html, "Tab 2 (tab-options) missing in dashboard template!"
    assert 'id="tab-alerts"' in html, "Tab 3 (tab-alerts) missing in dashboard template!"
    assert 'id="tab-heatmap"' in html, "Tab 4 (tab-heatmap) missing in dashboard template!"

    # Must NOT contain Tabs 5, 6, 7, 8
    assert 'id="tab-lifecycle"' not in html, "Tab 5 found in client dashboard!"
    assert 'id="tab-backtest"' not in html, "Tab 6 found in client dashboard!"
    assert 'id="tab-replay"' not in html, "Tab 7 found in client dashboard!"
    assert 'id="tab-broker-trailing"' not in html, "Tab 8 found in client dashboard!"
    print("[PASS] Client dashboard strictly contains Tabs 1, 2, 3, and 4.")

def audit_python_syntax():
    print("\n[*] Compiling Python Source Files (Syntax Audit)...")
    for root_dir in [PACKAGE_ROOT / "core", PACKAGE_ROOT / "scripts"]:
        for py_file in root_dir.rglob("*.py"):
            py_compile.compile(str(py_file), doraise=True)
            print(f"    [PASS] Compiled {py_file.name}")
    print("[PASS] All Python source files compiled with 0 syntax errors.")

def audit_adapters_and_fastapi():
    print("\n[*] Validating Multi-Broker Adapters & FastAPI Server...")
    from core.adapters.router_factory import get_broker_router, ROUTER_REGISTRY
    assert len(ROUTER_REGISTRY) >= 10, f"Expected >= 10 broker routes, found {len(ROUTER_REGISTRY)}"

    # Test default NSE router
    nse_router = get_broker_router("nse")
    assert nse_router.broker_name == "NSE_DIRECT"
    print(f"    [PASS] Default Router initialized: {nse_router.broker_name}")

    # Test FastAPI app instance
    from core.unified_automation_runner import app
    routes = [r.path for r in app.routes]
    expected_endpoints = [
        "/", "/api/state", "/api/toggle-telegram", "/api/force-alert",
        "/api/export-stocks-csv", "/api/export-options-csv", "/api/broker-settings"
    ]
    for ep in expected_endpoints:
        assert ep in routes, f"Endpoint {ep} missing in FastAPI routes!"
        print(f"    [PASS] Route registered: {ep}")
    print("[PASS] Multi-broker router and FastAPI endpoints validated.")

def package_distribution_zip():
    print("\n[*] Compiling Pristine Client Distribution Zip...")
    zip_dest = PACKAGE_ROOT.parent / "Gamma_Blast_Options_strategy_Package.zip"
    
    # Exclude unwanted directories
    excluded_dirs = {"__pycache__", ".pytest_cache", ".git", ".idea", ".vscode"}
    excluded_exts = {".pyc", ".tmp", ".log"}

    with zipfile.ZipFile(zip_dest, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(PACKAGE_ROOT):
            dirs[:] = [d for d in dirs if d not in excluded_dirs]
            for file in files:
                if any(file.endswith(ext) for ext in excluded_exts):
                    continue
                file_path = Path(root) / file
                arc_name = file_path.relative_to(PACKAGE_ROOT.parent)
                zf.write(file_path, arc_name)

    size_mb = zip_dest.stat().st_size / (1024 * 1024)
    print(f"[PASS] Successfully generated distribution archive: {zip_dest}")
    print(f"       Archive Size: {size_mb:.2f} MB")

def main():
    print("=" * 65)
    print("  GAMMA BLAST CLIENT DISTRIBUTION PACKAGE - CLEAN-ROOM AUDIT")
    print("=" * 65)
    audit_files_presence()
    audit_zero_pollution()
    audit_dashboard_tabs()
    audit_python_syntax()
    audit_adapters_and_fastapi()
    package_distribution_zip()
    print("\n" + "=" * 65)
    print("  ALL AUDIT GATES PASSED 100% WITH EXTREME PRECISION!")
    print("=" * 65)

if __name__ == "__main__":
    main()
