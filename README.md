> 🚀 **free trading signals — daily picks** — [start here](https://194-242-56-10.sslip.io/m/gh)

# Institutional Options Strategy Builder & Quantitative Terminal

[![Python](https://img.shields.io/badge/Python-3.13%2B-blue.svg?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100%2B-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Pytest](https://img.shields.io/badge/Tests-100%25%20Passing-brightgreen.svg?logo=pytest&logoColor=white)](tests/)
[![Market](https://img.shields.io/badge/Market-NSE%20India%20F%26O-orange.svg)](https://www.nseindia.com/)
[![License](https://img.shields.io/badge/License-Proprietary%20%2F%20Research-red.svg)](LICENSE)

An institutional-grade algorithmic quantitative trading terminal and options strategy development platform built for Equity Derivatives (F&O) on the Indian National Stock Exchange (NSE). The system brings together order flow microstructure, structural supply/demand pivot geometry, dealer gamma hedging dynamics (Vanna & Charm), and real-time multi-factor screening in a high-throughput, low-latency WebSocket workstation.

---

## 1. Executive Summary & Microstructure Edge

### The Structural Flaw of Retail "Max-OI" Trading
Traditional retail option strategies often naively buy the strike with the highest Open Interest (Max OI) after a chart breakout. In modern electronic microstructure, the Max OI strike is structurally an **Institutional Supply Wall**—a price level where market makers and institutional option writers hold concentrated short positions. Entering naked long calls at this wall without evidence of writer capitulation leads to severe time-decay losses (65–70% failure rate).

### The Trapped Writer Capitulation Engine
This platform addresses that structural flaw through a **4-Pillar Breakout Architecture**:
1. **Multi-Factor Zone Discovery**: Quantitative computation of structural Support & Resistance bands using Wilder's ATR(50) dynamic expansion, Camarilla H3/H4/L3/L4 pivots, and multi-timeframe swing staircases.
2. **Microstructure Confirmation Gate**: Rejection of intra-candle noise through strict 5-minute candle closing criteria, relative volume thresholding ($\text{RVOL} \ge 1.5\times$), and candle body dominance ($> 50\%$ directional expansion).
3. **Dealer Hedging Feedback Loop**: Strike resolution across Strikes 1–6 OTM evaluated against Call/Put OI contraction (unwinding), Volume-to-OI Velocity ($\text{VOI}$), and positive Gamma Convexity ($\Gamma$).
4. **Asymmetric Risk Management**: Volatility-adjusted position sizing, automated 1:2 and 1:3 risk-to-reward brackets, breakeven ratchets on Target 1 fill, trailing high-water marks, hard 48-hour time-stops, and expiry DTE roll protocols.

---

## 2. System Architecture

```mermaid
flowchart TD
    subgraph Data Layer [Data & Ingestion Layer]
        NSE[NSE Direct Feed] --> Ingestion[Data Ingestion Daemon]
        Dhan[DhanHQ API / Broker WebSockets] --> Ingestion
        Upstox[Upstox Analytics] --> Ingestion
        Ingestion --> OMS[OptionsMathSensor]
    end

    subgraph Quantitative Core [Institutional Quantitative Core]
        OMS --> PivotEngine[PineScript Structure & Camarilla Engine]
        OMS --> GreeksEngine[Second-Order Greeks Engine: Vanna / Charm]
        PivotEngine --> DailyZones[Daily S/R Zones: 09:20 AM IST]
        DailyZones --> WatchlistMgr[Watchlist Manager: Tab 2]
    end

    subgraph State Machine [Execution & Microstructure State Machine]
        WatchlistMgr --> MinuteWatcher[Minute Watcher Daemon]
        MinuteWatcher --> ConfFilter[5-Minute Bar Close & RVOL Filter]
        ConfFilter --> TriggerEngine[Microstructure Trigger Engine: Tab 3]
        TriggerEngine --> TrailingMgr[Trailing Stop & Ratchet Manager]
        TrailingMgr --> OrderRouter[Multi-Broker Gateway / Paper Engine]
    end

    subgraph Presentation [Presentation & Alerting]
        TriggerEngine --> FastAPIServer[FastAPI ASGI WebSocket Server]
        FastAPIServer --> TerminalUI[Institutional 9-Tab Terminal: Port 8910]
        TriggerEngine --> TelegramQueue[Telegram Bot Dispatcher: Forum Topics]
    end
```

---

## 3. The 4-Pillar Breakout Architecture

| Pillar | Focus | Quantitative Metric / Gate | Actionable Decision |
| :--- | :--- | :--- | :--- |
| **Pillar 1** | **Multi-Factor Zone Discovery** | Wilder's $\text{ATR}(50)$, Camarilla $H_3/H_4/L_3/L_4$, Pivot High/Low staircases | Generates immutable daily baseline zones at 09:20 AM IST |
| **Pillar 2** | **Microstructure Confirmation** | 5-Minute Bar Close $> R_2$ (or $< S_2$), $\text{RVOL} \ge 1.5\times$, Candle Body $> 50\%$ | Rejects false intra-bar wicks and liquidity sweeps |
| **Pillar 3** | **Dynamic Moneyness & Hedging** | Strikes 1 to 6 OTM, Negative $\Delta\text{OI}$ on Max OI, Volume-to-OI Velocity | Exploits market maker short-gamma hedging feedback loops |
| **Pillar 4** | **Asymmetric Risk Engine** | Stop at pivot invalidation, $T_1$ fill $\to$ Ratchet SL to Breakeven, $T_2$ full runner | Asymmetric payoff distribution with hard 48h capital protection |

---

## 4. The 9-Tab Real-Time WebSocket Terminal

The terminal delivers a multi-threaded, dark-theme quantitative dashboard served over high-speed WebSockets on `http://127.0.0.1:8910`:

- **Tab 1: System Health, Autonomous Clock & Broker Connectivity**
  - Live DhanHQ / NSE connection telemetry, token lifespan countdown, market session state machine (`PRE_MARKET`, `REGULAR_HOURS`, `POST_MARKET`), and automated morning catch-up daemon.
- **Tab 2: Resistance & Support Watchlist (Pure Rule-Based Discovery)**
  - Dynamic universe filtering of official NSE F&O equities. Separated CE (Resistance Proximity) and PE (Support Proximity) pipelines filtered strictly by $50\text{ EMA}$ macro trend and proximity scores without arbitrary caps.
- **Tab 3: Live Microstructure Breakout Triggers**
  - Real-time execution monitor tracking confirmed breakouts. Displays entry timestamp, spot price, trigger band, stop loss, Target 1, Target 2, and current signal lifecycle (`ACTIVE`, `TARGET_HIT`, `STOPPED`).
- **Tab 4: Dynamic Options Chain & 12 Gold/Silver Strike Matrix**
  - High-precision option chains resolving Strikes 1 through 6 OTM for CE and PE. Categorizes contracts into Institutional Gold/Silver tiers with real-time implied volatility (IV) and Greeks.
- **Tab 5: Real-Time Options Scanner & Live Telemetry**
  - Sub-second option contract monitor tracking unusual volume spikes, aggressive OI unwinding, and premium acceleration.
- **Tab 6: Second-Order Greeks & Volatility Surface**
  - Analytical suite computing **Vanna** ($\frac{\partial \Delta}{\partial \sigma}$), **Charm** ($-\frac{\partial \Delta}{\partial t}$), Max Pain, Put-Call Ratio (PCR), and dealer gamma exposure (GEX).
- **Tab 7: Multi-Day Swing vs. 0DTE Expiry Intraday Analytics**
  - Strategy regime separator isolating multi-day momentum runners from high-velocity afternoon expiry day gamma squeezes (1:15 PM – 3:15 PM IST).
- **Tab 8: Institutional 5-Year Backtest Visual Scorecard**
  - Comprehensive walk-forward performance analytics across 2021–2026: Annualized Sharpe, Profit Factor, Win Rate stability, Max Drawdown duration, and SEBI/STT transaction friction drag.
- **Tab 9: Live Telegram Channel & Topic Dispatcher**
  - Automated alert dispatcher formatting rich HTML blockquote signals directly into designated Telegram Supergroup Forum Topics with auto-pin capability.

---

## 5. Quantitative Mathematics & Formulations

### 5.1 Camarilla Pivot Levels
Calculated daily from previous session High ($H$), Low ($L$), and Close ($C$):
$$R_4 = C + (H - L) \times 1.1 / 2, \quad R_3 = C + (H - L) \times 1.1 / 4$$
$$S_3 = C - (H - L) \times 1.1 / 4, \quad S_4 = C - (H - L) \times 1.1 / 2$$

### 5.2 Black-Scholes First & Second-Order Greeks
For underlying spot $S$, strike $K$, risk-free rate $r$, volatility $\sigma$, and time to expiry $T$:
$$d_1 = \frac{\ln(S / K) + (r + \frac{1}{2}\sigma^2)T}{\sigma \sqrt{T}}, \quad d_2 = d_1 - \sigma \sqrt{T}$$

$$\text{Delta } (\Delta_{\text{call}}) = N(d_1), \quad \text{Gamma } (\Gamma) = \frac{N'(d_1)}{S \sigma \sqrt{T}}$$

$$\text{Vanna} = \frac{\partial \Delta}{\partial \sigma} = -\frac{d_2}{\sigma} N'(d_1), \quad \text{Charm} = -\frac{\partial \Delta}{\partial t} = N'(d_1) \left[ \frac{r d_1}{\sigma \sqrt{T}} - \frac{1 + d_1 d_2}{2 T} \right]$$

---

## 6. Installation & Quickstart Guide

### 6.1 Prerequisites
- Python 3.13 or 3.14 (64-bit)
- Windows 10/11, macOS, or Linux
- Git

### 6.2 Clone & Environment Setup
```bash
# Clone the repository
git clone https://github.com/Thejesh-k463/OPTIONS-STRATEGY-BUILDER.git
cd OPTIONS-STRATEGY-BUILDER

# Create virtual environment
python -m venv .venv

# Activate virtual environment
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 6.3 Configure Environment Variables
Copy the configuration template and fill in any optional credentials:
```bash
cp .env.example .env
```
> **Note**: The platform operates completely in **Zero-Broker Direct NSE Mode** by default. No broker login is mandatory to scan zones, generate watchlists, or monitor terminal charts.

### 6.4 Launching the Dashboard Terminal
#### Windows One-Click Interactive Launcher:
Double-click `start_my_dashboard.bat` or run:
```powershell
.\start_my_dashboard.bat
```

#### Headless Background Mode:
Double-click `run_my_dashboard.vbs` to run silently in the background.

#### Stopping the Terminal:
```powershell
.\stop_my_dashboard.bat
```

Open your browser at:
```text
http://127.0.0.1:8910
```

---

## 7. Clean-Room Test Suite & Verification

The codebase includes an exhaustive test harness covering Pine Script translation fidelity, options math, broker gateways, Telegram event loops, and watchlist rule gates.

Run the test suite:
```bash
# Set PYTHONPATH and execute pytest
pytest tests/test_gamma_blast_harness.py tests/test_pinescript_structure_engine.py tests/test_strategic_extensions.py tests/test_tab2_tab3_rigorous_gates.py tests/test_autonomous_premarket_clock.py -v
```

All 63 regression tests execute in clean-room isolation with a 100% pass rate.

---

## 8. Repository Structure

```text
OPTIONS-STRATEGY-BUILDER/
├── config/                                 # Strategy specifications and templates
│   ├── templates/                          # Sample CSV mappings and configs
│   ├── corporate-action-convention.json    # NSE corporate action rules
│   └── data-sources.yaml                   # Ingestion provider configurations
├── docs/                                   # Institutional architecture documentation
│   └── Gamma_Blast_Options_strategy_Setup_Guide.docx
├── experiments/                            # 5-Year historical backtest workbooks
│   └── run_5YEAR_5STRATEGIES_2021_2026/
├── harness/                                # Automated verification & audit harness
├── pine/                                   # Reference TradingView Pine Script indicators
├── scripts/                                # Backtest engines and utility scripts
│   ├── run_gamma_blast_5year_backtest.py
│   ├── run_gamma_blast_terminal.py
│   └── verify_dashboard_live.py
├── src/                                    # Primary source code
│   └── gamma_blast/
│       ├── adapters/                       # Multi-broker gateways (Dhan, Angel, Zerodha, Upstox, Fyers)
│       ├── core_pinescript_engine.py       # ATR and market structure pivot calculations
│       ├── daily_premarket_runner.py       # Autonomous 09:20 AM zone generator
│       ├── dashboard_server.py             # FastAPI ASGI WebSocket application
│       ├── dhan_options_resolver.py        # Dynamic 12 Gold/Silver strike resolver
│       ├── minute_watcher_daemon.py        # Microstructure trigger state machine
│       ├── options_math_sensor.py          # Black-Scholes & Greeks sensor
│       ├── second_order_greeks.py          # Vanna, Charm, and GEX calculations
│       ├── telegram_dispatcher.py          # Formatted Telegram alert engine
│       ├── trailing_stop_manager.py        # Dynamic trailing SL and ratchet engine
│       ├── watchlist_manager.py            # Rule-based watchlist filtering
│       └── templates/                      # High-speed responsive web terminal UI
├── tests/                                  # Complete automated unit and integration tests
├── .env.example                            # Sanitized configuration template
├── .gitignore                              # Comprehensive leak-prevention exclusion rules
├── AGENTS.md                               # System invariants & architectural boundary rules
├── requirements.txt                        # Core Python dependencies
├── start_my_dashboard.bat                  # One-click terminal launcher
└── stop_my_dashboard.bat                   # Terminal stop script
```

---

## 9. Security & Privacy Disclosure

- **Zero Hardcoded Secrets**: This public repository has been audited to guarantee that no active API tokens, private keys, broker access tokens, or personal Telegram chat IDs are present in git history.
- **Client Integrity**: The distribution engine enforces environment variable abstraction across all broker and data endpoints.
- **Safe Paper Simulation**: By default, `EXECUTION_MODE=PAPER` is active to prevent unintentional market order placement.

---

## 10. Disclaimer

*This software is published for research, educational, and quantitative engineering purposes only. Trading options and derivatives in the Indian equity markets involves substantial risk of capital loss and is not suitable for all investors. Mathematical models, backtest metrics, and gamma squeeze indications do not guarantee future profitability. Always consult a certified financial advisor before deploying capital into live financial markets.*


---

**📡 free trading signals — daily picks** → https://194-242-56-10.sslip.io/m/gh
