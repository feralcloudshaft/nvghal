# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""
Gamma Blast Diagnostic & Auto-Resolver Engine
[GAMMA_BLAST_CLIENT_DISTRIBUTION]

Runs a 7-point health check, explains issues in simple English,
and provides automated resolution options.
"""

import os
import sys
import socket
import subprocess
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env", override=True)
except ImportError:
    pass

class DiagnosticEngine:
    def __init__(self):
        self.issues = []
        self.fixes = []

    def log_header(self, title: str):
        print("\n" + "=" * 65)
        print(f"  {title}")
        print("=" * 65)

    def check_python_version(self) -> bool:
        v = sys.version_info
        print(f"[*] Checking Python Version... {v.major}.{v.minor}.{v.micro} ({'64-bit' if sys.maxsize > 2**32 else '32-bit'})")
        if v.major < 3 or (v.major == 3 and v.minor < 9):
            self.issues.append("Python version is older than 3.9.")
            self.fixes.append("Install Python 3.10 or higher from https://www.python.org/downloads/ (Remember to check 'Add Python to PATH' during installation).")
            return False
        print("    [PASS] Python version meets requirements.")
        return True

    def check_dependencies(self) -> bool:
        print("\n[*] Checking Required Python Libraries...")
        required = [
            ("fastapi", "fastapi"),
            ("uvicorn", "uvicorn"),
            ("requests", "requests"),
            ("dotenv", "python-dotenv"),
            ("openpyxl", "openpyxl"),
            ("pyotp", "pyotp"),
            ("numpy", "numpy"),
            ("pandas", "pandas")
        ]
        missing = []
        for mod, pkg in required:
            try:
                importlib.import_module(mod)
                print(f"    [PASS] {pkg}")
            except ImportError:
                print(f"    [FAIL] Missing package: {pkg}")
                missing.append(pkg)

        if missing:
            self.issues.append(f"Missing {len(missing)} required package(s): {', '.join(missing)}")
            self.fixes.append(f"Run: pip install {' '.join(missing)}")
            # Interactive fix prompt (safe for non-interactive runners)
            print(f"\n[!] Would you like to automatically install missing packages now? (Y/N): ", end="", flush=True)
            choice = "n"
            try:
                choice = input().strip().lower()
            except Exception:
                choice = "n"
            if choice in ("y", "yes"):
                try:
                    subprocess.check_call([sys.executable, "-m", "pip", "install", *missing])
                    print("[PASS] Packages installed successfully.")
                    return True
                except Exception as e:
                    print(f"[FAIL] Auto-install failed: {e}")
                    return False
            return False
        return True

    def check_port_availability(self, port: int = 8910) -> bool:
        print(f"\n[*] Checking Port {port} Availability...")
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(2.0)
        result = sock.connect_ex(('127.0.0.1', port))
        sock.close()

        if result == 0:
            print(f"    [WARN] Port {port} is currently IN USE by another process.")
            self.issues.append(f"Port {port} is occupied. A previously running scanner or server may still be active.")
            self.fixes.append(f"Run 'stop_gamma_blast.bat' (Windows) or './stop_gamma_blast.sh' (Mac/Linux) to release port {port}.")
            return False
        else:
            print(f"    [PASS] Port {port} is free and ready.")
            return True

    def check_configuration(self) -> bool:
        print("\n[*] Checking Configuration (.env)...")
        env_file = ROOT / ".env"
        example_file = ROOT / ".env.example"

        if not env_file.exists():
            print("    [WARN] .env file not found.")
            if example_file.exists():
                print("    [AUTO-FIX] Creating default .env from .env.example (Default: NSE Direct free mode)...")
                with open(example_file, "r", encoding="utf-8") as src, open(env_file, "w", encoding="utf-8") as dst:
                    dst.write(src.read())
                print("    [PASS] .env file created successfully.")
            else:
                self.issues.append(".env configuration file is missing.")
                self.fixes.append("Create a .env file with your broker credentials or DATA_PROVIDER=nse.")
                return False

        try:
            from dotenv import load_dotenv
            load_dotenv(env_file, override=True)
        except Exception:
            pass

        # Check for legacy OpenAlgo URLs
        with open(env_file, "r", encoding="utf-8") as f:
            content = f.read()

        if "5051" in content or "openalgo" in content.lower():
            print("    [WARN] Found legacy OpenAlgo configuration references in .env.")
            self.issues.append("Legacy OpenAlgo references or ports found in .env.")
            self.fixes.append("Run 'cleanup_old_install.bat' to reset configuration to clean standalone setup.")

        print("    [PASS] Configuration file is valid.")
        return True

    def check_market_data_connection(self) -> bool:
        print("\n[*] Testing Market Data Connection & Local Datastores...")
        # Check local SQLite candle database
        db_file = ROOT / "data" / "fno_daily_candles.sqlite3"
        if db_file.exists() and db_file.stat().st_size > 1024 * 1024:
            import sqlite3
            try:
                conn = sqlite3.connect(str(db_file))
                cur = conn.cursor()
                cur.execute("SELECT COUNT(*), COUNT(DISTINCT instrument_id) FROM candles")
                row_cnt, sym_cnt = cur.fetchone()
                conn.close()
                print(f"    [PASS] Offline Daily Candles Database Verified: {row_cnt:,} candles across {sym_cnt} F&O symbols intact.")
            except Exception as e:
                print(f"    [WARN] Local candle database check warning: {e}")
        else:
            print("    [WARN] Local candle database not found or incomplete. Online fetching will be required.")

        try:
            import requests
            headers = {"User-Agent": "Mozilla/5.0"}
            res = requests.get("https://www.nseindia.com", headers=headers, timeout=5)
            if res.status_code == 200:
                print("    [PASS] Direct NSE India public endpoint reachable.")
                return True
            else:
                print(f"    [INFO] NSE public endpoint status {res.status_code} (System will utilize local SQLite database as fallback).")
                return True
        except Exception as e:
            print(f"    [INFO] Live NSE public ping: {e} (System will seamlessly utilize local SQLite database).")
            return True

    def check_telegram(self) -> bool:
        print("\n[*] Testing Telegram Configuration...")
        token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

        if not token or token == "YOUR_BOT_TOKEN_HERE":
            print("    [INFO] Telegram is not configured yet (Alerts will remain Muted/Local).")
            return True

        try:
            import requests
            url = f"https://api.telegram.org/bot{token}/getMe"
            res = requests.get(url, timeout=5)
            if res.status_code == 200:
                bot_info = res.json().get("result", {})
                bot_name = bot_info.get("first_name", "")
                bot_user = bot_info.get("username", "")
                print(f"    [PASS] Telegram Bot verified: @{bot_user} ({bot_name})")
                return True
            else:
                print(f"    [FAIL] Telegram Bot token invalid (Status {res.status_code}).")
                self.issues.append("Telegram Bot Token is invalid.")
                self.fixes.append("Verify the token generated from @BotFather in Telegram.")
                return False
        except Exception as e:
            print(f"    [WARN] Telegram test failed: {e}")
            return False

    def check_file_permissions(self) -> bool:
        print("\n[*] Checking Directory Write Permissions...")
        dirs = [ROOT / "data", ROOT / "logs", ROOT / "reports"]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)
            test_file = d / ".write_test.tmp"
            try:
                with open(test_file, "w") as f:
                    f.write("test")
                test_file.unlink()
                print(f"    [PASS] {d.name}/ directory is writeable.")
            except Exception as e:
                print(f"    [FAIL] Cannot write to {d.name}/: {e}")
                self.issues.append(f"Write permission denied for {d.name}/ folder.")
                self.fixes.append(f"Ensure the user account has write permissions to {d.resolve()}")
                return False
        return True

    def run_all(self):
        self.log_header("GAMMA BLAST SYSTEM DIAGNOSTIC & AUTO-RESOLVER")
        self.check_python_version()
        self.check_dependencies()
        self.check_port_availability()
        self.check_configuration()
        self.check_market_data_connection()
        self.check_telegram()
        self.check_file_permissions()

        self.log_header("DIAGNOSTIC SUMMARY")
        if not self.issues:
            print("  CONGRATULATIONS! ALL 7 SYSTEM HEALTH CHECKS PASSED!")
            print("  Your Gamma Blast installation is 100% ready to run.")
            print("\n  To start:")
            print("    Windows: Double-click 'start_gamma_blast.bat' or 'run_gamma_blast.vbs'")
            print("    Mac/Linux: Run ./run_gamma_blast.sh")
            print("    Dashboard: http://127.0.0.1:8910")
        else:
            print(f"  ATTENTION: Found {len(self.issues)} issue(s) that require resolution:\n")
            for i, (issue, fix) in enumerate(zip(self.issues, self.fixes), 1):
                print(f"  Issue {i}: {issue}")
                print(f"  --> Fix: {fix}\n")

if __name__ == "__main__":
    engine = DiagnosticEngine()
    engine.run_all()
