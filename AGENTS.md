# AGENTS.md - System Rules & Boundaries

### 1. Invariants
- Mathematical calculations must strictly route through `OptionsMathSensor`.
- Do not output naked short option recommendations without an explicit stop-loss contract.
- Any network tool call to Telegram, broker APIs, or databases must contain a signed verification receipt from the Evaluator.

### 2. Error Recovery Runbook
- If a Pydantic schema validation fails: return error text to the generator; do not guess parameters.
- If margin is exceeded: adjust leg spreads outward or reduce contract multiplier.
- If retry count hits 3: halt pipeline, persist state to `run_state.json`, and trigger a manual review alert.

### 3. Post-Backtest Multi-Layered Analysis & Horizon Protocol
- **Zero Mid-Cycle Parameter Drift (Baseline Immobility)**: Strategy parameters, filters, and entry/exit triggers are strictly immutable during the baseline discovery phase across all historical horizons (3Y, 5Y, 10Y, 15Y) to eliminate p-hacking, curve-fitting, and look-ahead bias.
- **Mandatory ULTRATHINK Post-Mortem**: After completing each backtest run, the Principal Quantitative Researcher must conduct a multi-layered econometric evaluation covering:
  1. Walk-forward cross-sectional stability (yearly Win Rate, Profit Factor, Sharpe drift).
  2. Tail-risk and black-swan stress behavior (Max Drawdown, duration, worst-session loss).
  3. Real-world execution friction drag (STT, exchange fees, SEBI, GST, dynamic slippage).
  4. Cross-strategy alpha orthogonality and portfolio diversification benefit.
- **Empirical Recommendation Gate**: Deliver a reasoned, non-hallucinatory recommendation on whether to advance to the next historical regime horizon or trigger model enhancements, supported by empirical quantitative data.

### 4. Visual Scorecard & Reporting Deliverables
- Every backtest iteration must generate:
  1. Consolidated and individual multi-tab Excel workbooks (with formulas, summaries, and raw trade logs).
  2. Consolidated and individual institutional Markdown reports.
  3. 5 visual scorecard images adhering strictly to the standardized "Liquidity Vacuum Scorecard" dark-theme dashboard layout (slate-blue background, KPI summary cards, win/loss ring pie charts, cumulative equity curves, monthly PnL bars, and trade distribution histograms).

### 5. Mandatory Operational & Workflow Directives (User Rules)
- **RULE 1 (Task Mapping, Segregation & Robust Execution)**:
  Whenever a user request contains multiple points, sub-items, or complex multi-faceted requirements:
  1. Map the complete end-to-end workflow before taking action.
  2. Segregate tasks into discrete, logically isolated sub-tasks with unambiguous criteria.
  3. Formulate a rigorous, robust implementation plan covering data models, interfaces, edge cases, and side-effects.
  4. Execute tasks with extreme engineering precision, ensuring baseline invariants and system boundaries remain intact.
- **RULE 2 (Sequential Skill Audit & Harness Engineering Gate)**:
  Audit completed tasks one-by-one using project skills and test harness engineering.
  Every single item, modified script, UI template, database schema, and documentation deliverable must be verified through clean-room execution tests before producing the final output. Flawless verification is mandatory prior to completion.

---

📡 free trading signals — daily picks → [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
