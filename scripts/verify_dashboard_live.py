import urllib.request
import json
import time

def test_endpoints():
    base = "http://127.0.0.1:8910"
    for ep in ["/api/status", "/api/watchlists", "/api/options-watchlist", "/api/backtest-analytics"]:
        try:
            with urllib.request.urlopen(base + ep, timeout=5) as r:
                data = json.loads(r.read().decode())
                print(f"=== {ep} ===")
                if ep == "/api/status":
                    print(f"Status: {data.get('status')}")
                    print(f"Universe: {data.get('universeCount')}")
                    print(f"Step 4 (Resistance): {data.get('step4Count')}")
                    print(f"Step 5 (Support): {data.get('step5Count')}")
                    print(f"Options Count: {data.get('optionsCount')}")
                elif ep == "/api/watchlists":
                    res = [s['symbol'] for s in data.get('resistance_watchlist', [])]
                    sup = [s['symbol'] for s in data.get('support_watchlist', [])]
                    print(f"Resistance Watchlist ({len(res)}): {res}")
                    print(f"Support Watchlist ({len(sup)}): {sup}")
                elif ep == "/api/options-watchlist":
                    opts = data.get('options', [])
                    ce = [f"{o['symbol']} {o['strike']} CE ({o.get('tier')})" for o in data.get('ce_options', [])]
                    pe = [f"{o['symbol']} {o['strike']} PE ({o.get('tier')})" for o in data.get('pe_options', [])]
                    print(f"CE Options ({len(ce)}): {ce}")
                    print(f"PE Options ({len(pe)}): {pe}")
                    print(f"Total Options: {len(opts)}")
                elif ep == "/api/backtest-analytics":
                    m = data.get('metrics', {})
                    print(f"Model: {data.get('model')}")
                    print(f"Total Trades: {m.get('total_trades')}")
                    print(f"Win Rate: {m.get('win_rate')}%")
                    print(f"Profit Factor: {m.get('profit_factor')}x")
                    print(f"Net PnL: Rs. {m.get('total_net_pnl', 0):,.2f}")
                    print(f"Friction: Rs. {m.get('total_friction', 0):,.2f}")
        except Exception as e:
            print(f"ERROR on {ep}: {e}")

if __name__ == "__main__":
    test_endpoints()
