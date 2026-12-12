# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""
FYERS API v3 Broker Adapter
[GAMMA_BLAST_CLIENT_DISTRIBUTION]

Provider: FYERS Securities
Documentation: https://myapi.fyers.in/docs/
Cost: Free
Token Validity: 1 Trading Day
"""

import os
import logging
import requests
from typing import Dict, List, Any, Optional
from core.adapters.base_router import AbstractBrokerRouter

logger = logging.getLogger("fyers_adapter")

class FyersAdapter(AbstractBrokerRouter):
    BASE_URL = "https://api-t1.fyers.in/data"

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__("FYERS", config)
        self.app_id = self.config.get("app_id") or os.getenv("FYERS_APP_ID", "")
        self.access_token = self.config.get("access_token") or os.getenv("FYERS_ACCESS_TOKEN", "")
        self.is_authenticated = bool(self.app_id and self.access_token)

    def authenticate(self, client_id: str = "", access_token: str = "", **kwargs) -> bool:
        if client_id:
            self.app_id = client_id
        if access_token:
            self.access_token = access_token
        self.is_authenticated = bool(self.app_id and self.access_token)
        return self.is_authenticated

    def _get_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"{self.app_id}:{self.access_token}",
            "Content-Type": "application/json"
        }

    def get_quote(self, symbol: str, security_id: Optional[str] = None) -> Dict[str, Any]:
        if not self.is_authenticated:
            return {"symbol": symbol, "ltp": 0.0, "source": "FYERS_UNAUTH"}
        fyers_sym = f"NSE:{symbol}-EQ"
        url = f"{self.BASE_URL}/quotes?symbols={fyers_sym}"
        try:
            res = requests.get(url, headers=self._get_headers(), timeout=4)
            if res.status_code == 200:
                data = res.json().get("d", [])
                if data:
                    v = data[0].get("v", {})
                    return {
                        "symbol": symbol,
                        "ltp": float(v.get("lp", 0.0)),
                        "source": "FYERS"
                    }
        except Exception as e:
            logger.error(f"[FYERS] Quote error for {symbol}: {e}")
    def get_all_fno_quotes(self, symbols: Optional[List[str]] = None) -> Dict[str, Any]:
        """Fetches live quotes for all F&O underlyings via FYERS API v3 multi-quote endpoint."""
        if not self.is_authenticated:
            return self._get_offline_fallback_quotes()

        from pathlib import Path
        import json
        if not symbols:
            universe_file = Path(__file__).resolve().parents[2] / "data" / "official_nse_fno_universe.json"
            if universe_file.exists():
                try:
                    with open(universe_file, "r", encoding="utf-8") as f:
                        symbols = json.load(f).get("symbols", [])
                except Exception:
                    symbols = []
        if not symbols:
            return self._get_offline_fallback_quotes()

        out = {}
        chunk_size = 45
        for i in range(0, len(symbols), chunk_size):
            chunk = symbols[i:i + chunk_size]
            syms_param = ",".join([f"NSE:{s}-EQ" for s in chunk])
            url = f"{self.BASE_URL}/quotes?symbols={syms_param}"
            try:
                res = requests.get(url, headers=self._get_headers(), timeout=5)
                if res.status_code == 200:
                    for item in res.json().get("d", []):
                        raw_s = item.get("n", "")  # e.g. NSE:RELIANCE-EQ
                        sym = raw_s.replace("NSE:", "").replace("-EQ", "")
                        v = item.get("v", {})
                        out[sym] = {
                            "symbol": sym,
                            "ltp": float(v.get("lp", 0.0)),
                            "source": "FYERS_LIVE"
                        }
                else:
                    logger.warning(f"[FYERS] Batch quote returned status {res.status_code}")
            except Exception as e:
                logger.error(f"[FYERS] Batch quote error: {e}")

        if not out:
            return self._get_offline_fallback_quotes()
        return out

    def get_option_chain(self, symbol: str) -> Dict[str, Any]:
        return {}
