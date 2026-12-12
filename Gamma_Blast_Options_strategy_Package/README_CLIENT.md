# GAMMA BLAST OPTIONS STRATEGY — CLIENT DISTRIBUTION PACKAGE (v2.0)
## Autonomous Headless Scanner, 4-Tab Client Terminal & Multi-Broker Suite

---

## 1. Quick Start Guide (One Double-Click Startup)

Gamma Blast is engineered to run as a single, fully autonomous background application. It requires **zero daily maintenance** and does not clutter your desktop or taskbar.

### Windows (One Double-Click)
1. **Start**: Double-click [`start_gamma_blast.bat`](file:///t:/Thejesh/GEMINI-ANITIGRAVITY/OPTIONS-STRATEGY-BUILDER/Gamma_Blast_Options_strategy_Package/start_gamma_blast.bat) or [`run_gamma_blast.vbs`](file:///t:/Thejesh/GEMINI-ANITIGRAVITY/OPTIONS-STRATEGY-BUILDER/Gamma_Blast_Options_strategy_Package/run_gamma_blast.vbs).
   - The scanner launches in windowless background mode using `pythonw.exe`.
   - **Nothing appears on the taskbar** and no command prompt window stays open.
2. **View Dashboard**: Double-click [`open_dashboard.bat`](file:///t:/Thejesh/GEMINI-ANITIGRAVITY/OPTIONS-STRATEGY-BUILDER/Gamma_Blast_Options_strategy_Package/open_dashboard.bat) to open the live web terminal at `http://127.0.0.1:8910`.
3. **Stop**: Double-click [`stop_gamma_blast.bat`](file:///t:/Thejesh/GEMINI-ANITIGRAVITY/OPTIONS-STRATEGY-BUILDER/Gamma_Blast_Options_strategy_Package/stop_gamma_blast.bat) anytime to cleanly terminate background processes.

### macOS & Linux
1. **Start**: Open Terminal, navigate to the folder, and run:
   ```bash
   ./run_gamma_blast.sh
   ```
   *(Runs detached in background via `nohup` & `disown`)*
2. **View Dashboard**: Run `./open_dashboard.sh` or open `http://127.0.0.1:8910` in Chrome/Safari.
3. **Stop**: Run `./stop_gamma_blast.sh`.

---

## 2. 24/7 Autonomous Clock Engine (Set & Forget)

If you leave the scanner running continuously on your laptop, desktop, or cloud VPS, it automatically orchestrates its trading lifecycle based on **Indian Standard Time (IST)**:

```
+-----------------------------------------------------------------------------------------+
|                                24/7 AUTONOMOUS SCHEDULE                                  |
+-----------------------------------------------------------------------------------------+
|  09:00 AM - 09:15 AM IST  -->  PRE-MARKET ENGINE (S&R Zones, ATR(50), 50-EMA Map)       |
|  09:15 AM - 03:30 PM IST  -->  LIVE MARKET SCANNER (3.5s Scan Loop, 5m Microstructure)  |
|  03:30 PM ONWARDS         -->  POST-MARKET STANDBY (Persists state, enters sleep mode)  |
|  WEEKENDS & NSE HOLIDAYS  -->  STANDBY SLEEP (Auto-wakes up at 09:00 AM next trading day)  |
+-----------------------------------------------------------------------------------------+
```

- **09:00 AM IST**: Wakes up and automatically executes the pre-market S&D analysis. It calculates Pine Script Volatility S&D zones, ATR(50), 50-EMA trend alignment, and populates the approaching radar.
- **09:15 AM IST**: Seamlessly transitions into real-time live scanning. Scans all 215 F&O stocks every 3.5 seconds, monitors 5-minute candle microstructure, and generates Gamma Blast trade triggers.
- **03:30 PM IST**: Market closes. The runner archives the session watchlists, saves daily state, and enters low-power standby mode until 09:00 AM the next trading morning.
- **Weekends & NSE Holidays**: Stays in standby sleep, automatically waking up on the next active trading morning.
- **Mid-Day Startup Resilience**: If you start the software at 11:30 AM mid-market, it automatically checks if today's S&R zones exist; if not, it runs a 5-second premarket catchup and commences live scanning immediately!

---

## 3. Streamlined 4-Tab Client Terminal

The client web interface (`http://127.0.0.1:8910`) features strictly **Tabs 1, 2, 3, and 4**:

| Tab | Name | Description & Capabilities |
| :--- | :--- | :--- |
| **Tab 1** | **Stock Watchlists** | Displays ranked **Resistance (Calls Target)** and **Support (Puts Target)** stocks based on Composite Velocity + RVOL + Proximity score, 50-EMA Trend Gate, zone boundaries, and distance %. Includes one-click Table Copy and CSV Export. |
| **Tab 2** | **High-Convexity Options** | Displays active option contracts filtered by Delta ($0.15\text{--}0.45$), Gamma Convexity ($\Gamma/\text{LTP} \ge 0.15$), and Spread Guard ($\le 3.0\%$). Features clean single-line copy format without buy/sell keywords: `FEDERALBNK 27 OCT 330 PE @ 9.45 \| LOT: 2500`. |
| **Tab 3** | **Trade Alerts & Ideas** | Real-time 5-minute candle microstructure Phase 1-3 confirmed breakout triggers with Entry, Stop Loss (25%), Target 1 (1:2), Target 2 (1:3.5), lot sizes, and manual Force Alert dispatch button. |
| **Tab 4** | **Structural S&D Heatmap** | Interactive visual grid of all 215 F&O stocks color-coded by zone proximity (Green = Near Resistance, Cyan = Near Support, Gray = Neutral). |

---

## 4. System Diagnostic & Auto-Resolver Tool

If you ever encounter an issue (e.g. missing package, port occupied, invalid credentials), run the automated diagnostic tool:
- **Windows**: Double-click [`diagnose_and_fix.bat`](file:///t:/Thejesh/GEMINI-ANITIGRAVITY/OPTIONS-STRATEGY-BUILDER/Gamma_Blast_Options_strategy_Package/diagnose_and_fix.bat)
- **Mac/Linux**: Run `./diagnose_and_fix.sh`

The diagnostic engine performs a **7-point health check**:
1. Python version ($\ge 3.9$, 64-bit).
2. Required packages (FastAPI, Uvicorn, Requests, Python-Dotenv, OpenPyXL, PyOTP, etc.) with **one-click automatic installation**.
3. Port 8910 availability (identifies conflicting processes and offers to free the port).
4. Configuration audit (`.env` validation and removal of legacy OpenAlgo references).
5. Market data connectivity check (tests live connection to NSE or configured broker).
6. Telegram Bot Token & Chat ID verification.
7. Directory write permissions (`data/`, `logs/`, `reports/`).

---

## 5. Multi-Broker Data & Direct NSE Setup Guide

Gamma Blast supports **9 Indian Brokers** plus a **100% Free Direct NSE Fallback**:

| Broker | API System | Cost | Token Validity | How to Configure in `.env` |
| :--- | :--- | :--- | :--- | :--- |
| **NSE Direct** *(Default)* | Public NSE Web Endpoints | **100% Free** (No account needed) | Permanent (Auto-cookies) | `DATA_PROVIDER=nse` *(Default, ready to run)* |
| **Dhan** | DhanHQ OpenAPI v2 | Free | **30 Days** (Longest validity) | `DATA_PROVIDER=dhan`<br>`DHAN_CLIENT_ID=...`<br>`DHAN_ACCESS_TOKEN=...` |
| **Zerodha** | KiteConnect v3 | ₹500/mo | 1 Trading Day (06:00 AM) | `DATA_PROVIDER=zerodha`<br>`ZERODHA_API_KEY=...`<br>`ZERODHA_ACCESS_TOKEN=...` |
| **Angel One** | SmartAPI v2 | Free | 24 Hours (**Auto-login via TOTP**) | `DATA_PROVIDER=angel`<br>`ANGEL_API_KEY=...`<br>`ANGEL_CLIENT_CODE=...`<br>`ANGEL_PIN=...`<br>`ANGEL_TOTP_SECRET=...` |
| **FYERS** | Fyers API v3 | Free | 1 Trading Day | `DATA_PROVIDER=fyers`<br>`FYERS_APP_ID=...`<br>`FYERS_ACCESS_TOKEN=...` |
| **Kotak Neo** | Neo API v2 | Free (Trade Free) | 24 Hours | `DATA_PROVIDER=kotak`<br>`KOTAK_CONSUMER_KEY=...`<br>`KOTAK_MOBILE_NUMBER=...` |
| **Upstox** | Upstox API v2 | Free / Nominal | 1 Trading Day | `DATA_PROVIDER=upstox`<br>`UPSTOX_API_KEY=...`<br>`UPSTOX_ACCESS_TOKEN=...` |
| **FlatTrade** | Noren API | Free (Zero Brokerage) | 1 Trading Day (Auto-TOTP) | `DATA_PROVIDER=flattrade`<br>`FLATTRADE_USER_ID=...`<br>`FLATTRADE_API_KEY=...` |
| **Profitmart** | XTS Market Data API | Nominal | 24 Hours | `DATA_PROVIDER=profitmart`<br>`PROFITMART_APP_KEY=...` |
| **Sharekhan** | TradeTiger API | Broker Plan | 1 Trading Day | `DATA_PROVIDER=sharekhan`<br>`SHAREKHAN_API_KEY=...` |

> [!TIP]
> **No Broker API? No Problem!** The package runs out of the box using `DATA_PROVIDER=nse`. It queries official NSE real-time quotes with automated cookie rotation and zero login required!

---

## 6. Anti-Pollution Cleanup Utility

If you previously tested older versions of the package or had OpenAlgo instances running, running this script cleans out all old caches and prevents port/database conflicts:
- **Windows**: Double-click [`cleanup_old_install.bat`](file:///t:/Thejesh/GEMINI-ANITIGRAVITY/OPTIONS-STRATEGY-BUILDER/Gamma_Blast_Options_strategy_Package/cleanup_old_install.bat)
- **Mac/Linux**: Run `./cleanup_old_install.sh`

### What It Cleans:
1. Terminates any dangling processes on port 8910.
2. Purges all `__pycache__` and `.pyc` files.
3. Completely removes legacy OpenAlgo templates and references to ports `5050`, `5051`, or `8766`.
4. Deletes obsolete scorecard image folders (`reports/scorecards/`).
5. Resets runtime JSON files (`data/active_watchlists_state.json`) to clean initial state.

---

## 7. Step-by-Step Visual Telegram Setup Guide

Follow these 4 simple steps to connect Gamma Blast to your Telegram:

### Step 1: Create Your Bot via @BotFather
1. Open Telegram and search for `@BotFather` (ensure it has the verified blue checkmark).
2. Click **Start** and send the command:
   ```text
   /newbot
   ```
3. Enter a friendly display name (e.g. `Gamma Blast Alerts`).
4. Enter a unique username ending in `bot` (e.g. `my_gamma_blast_alerts_bot`).
5. BotFather will reply with your **HTTP API Token**:
   ```text
   1234567890:ABCdefGHIjklMNOpqrSTUvwxYZ
   ```
6. Copy this token and paste it into `.env` as `TELEGRAM_BOT_TOKEN=...`.

### Step 2: Add Bot as Administrator to Your Group
1. Create a Telegram Group or Channel (or use an existing one).
2. Open Group Settings $\to$ **Administrators** $\to$ **Add Admin**.
3. Search for your bot's username and add it.
4. Ensure the permission **"Post Messages"** (or Send Messages) is enabled.

### Step 3: Extract Your Numeric Chat ID
- For Supergroups and Channels, Telegram Chat IDs **always begin with `-100`** (e.g., `-1001234567890`).
- **Method A (Web Telegram)**: Open Web Telegram (`web.telegram.org`), click your group, look at the browser URL:
  `https://web.telegram.org/a/#-1001234567890_8` $\to$ The Chat ID is `-1001234567890`.
- **Method B (RawDataBot)**: Add `@RawDataBot` to your group. It will print a JSON message showing `"chat": { "id": -1001234567890 }`. Remove the bot afterwards.

### Step 4: Extract Topic ID (If Using Forum Topics)
- If your group has "Topics" enabled: Right click on the specific topic header (e.g. `GAMMA LIQUIDITY VACUUM`) $\to$ Click **Copy Link**.
- The copied link format is:
  `https://t.me/c/4433118372/8`
- The last number in the link is your **Topic ID**: `8`.
- If your group does **not** have topics enabled, set `TELEGRAM_TOPIC_ID=0`.

---

## 8. Quantitative Backtest Report Deliverable

In compliance with professional standards, heavy image posters have been stripped from the client distribution.
The authoritative institutional backtest report is located at:
- Multi-Tab Quantitative Model: [`reports/Gamma_Blast_Options_strategy_Report.xlsx`](file:///t:/Thejesh/GEMINI-ANITIGRAVITY/OPTIONS-STRATEGY-BUILDER/Gamma_Blast_Options_strategy_Package/reports/Gamma_Blast_Options_strategy_Report.xlsx)
  - Features consolidated executive summaries, yearly walk-forward breakdown (2021–2026), Sharpe/Sortino ratios, tail-risk metrics, and raw audited trade logs with live formulas.
- Executive Markdown Summary: [`reports/Gamma_Blast_Options_strategy_Report.md`](file:///t:/Thejesh/GEMINI-ANITIGRAVITY/OPTIONS-STRATEGY-BUILDER/Gamma_Blast_Options_strategy_Package/reports/Gamma_Blast_Options_strategy_Report.md)

---

## 9. Verification & Clean-Room Audit
To verify all package dependencies and structural integrity:
```bash
python scripts/verify_package_integrity.py
```
*(Verifies 100% clean-room test harness pass across all core modules).*


---

[📡 free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
