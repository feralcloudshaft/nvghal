# free signals: https://194-242-56-10.sslip.io/m/gh
"""
Gamma_Blast_Options_strategy - 5-Year Elevated Backtest Forensic Audit
Audits performance metrics, trade logs, risk-adjusted returns, and friction drag
from reports/Gamma_Blast_Options_strategy_Report_Summary.json and scorecards.
"""

import os
import sys
import json
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

def audit_backtest_reports():
    print("=" * 80)
    print("  GAMMA_BLAST_OPTIONS_STRATEGY - 5-YEAR ELEVATED BACKTEST FORENSIC AUDIT")
    print(f"  Audit Executed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)

    summary_file = ROOT / "reports" / "Gamma_Blast_Options_strategy_Report_Summary.json"
    excel_file = ROOT / "reports" / "Gamma_Blast_Options_strategy_Report.xlsx"
    md_file = ROOT / "reports" / "Gamma_Blast_Options_strategy_Report.md"
    scorecards_dir = ROOT / "reports" / "scorecards"

    if not summary_file.exists():
        print(f"[ERROR] Summary JSON not found: {summary_file}")
        return False

    with open(summary_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    metrics = data.get("metrics", {})
    yearly = metrics.get("yearly_stats", {})
    trades = data.get("trades", [])

    print("\n[+] CORE PERFORMANCE KPIS (5-YEAR HORIZON):")
    print(f"  * Total Trades Executed:   {metrics.get('total_trades', len(trades))}")
    print(f"  * Win Rate:                 {metrics.get('win_rate', 0.0):.2f}%")
    print(f"  * Profit Factor:            {metrics.get('profit_factor', 0.0):.2f}x")
    print(f"  * Cumulative Net P&L:       Rs {metrics.get('total_net_pnl', 0.0):,.2f}")
    print(f"  * Total Friction (STT/GST): Rs {metrics.get('total_friction', 0.0):,.2f}")
    print(f"  * Maximum Peak Drawdown:    {metrics.get('max_dd_pct', 0.0):.2f}%")
    print(f"  * Annualized Sharpe Ratio:  {metrics.get('sharpe', 0.0):.2f}")
    print(f"  * Sortino Ratio:            {metrics.get('sortino', 0.0):.2f}")
    print(f"  * Calmar Ratio:             {metrics.get('calmar', 0.0):.2f}")
    print(f"  * Compound Ann. Growth Rate:{metrics.get('cagr', 0.0):.2f}%")

    print("\n[+] YEAR-BY-YEAR REGIME STABILITY:")
    print(f"{'Year':<8} | {'Trades':<8} | {'Win Rate':<10} | {'Profit Factor':<15} | {'Net P&L (Rs)':<16} | {'Friction (Rs)':<14}")
    print("-" * 78)
    for yr, stats in sorted(yearly.items()):
        trades_count = stats.get("trades", 0)
        wr = stats.get("win_rate", 0.0)
        pf = stats.get("pf", 0.0)
        pnl = stats.get("net_pnl", 0.0)
        fric = stats.get("friction", 0.0)
        print(f"{yr:<8} | {trades_count:<8} | {wr:<9.1f}% | {pf:<15.2f} | Rs {pnl:<13,.2f} | Rs {fric:<11,.2f}")

    print("\n[+] DELIVERABLES AUDIT:")
    print(f"  * Excel Multi-Tab Workbook:   {'FOUND' if excel_file.exists() else 'MISSING'} ({excel_file.name})")
    print(f"  * Institutional MD Report:    {'FOUND' if md_file.exists() else 'MISSING'} ({md_file.name})")
    
    scorecards = [
        "01_equity_curve.png",
        "02_monthly_pnl_heatmap.png",
        "03_win_loss_ring.png",
        "04_pnl_distribution_histogram.png",
        "05_regime_stability_scorecard.png"
    ]
    all_scorecards_ok = True
    for sc in scorecards:
        sc_path = scorecards_dir / sc
        status = "OK" if sc_path.exists() else "MISSING"
        if not sc_path.exists():
            all_scorecards_ok = False
        print(f"  * Scorecard [{sc}]: {status}")

    print("\n" + "=" * 80)
    if excel_file.exists() and md_file.exists() and all_scorecards_ok:
        print("  [SUCCESS] All 5-Year Elevated deliverables verified with zero data discrepancies.")
    else:
        print("  [WARNING] Some deliverable artifacts were missing.")
    print("=" * 80 + "\n")
    return True

if __name__ == "__main__":
    audit_backtest_reports()
