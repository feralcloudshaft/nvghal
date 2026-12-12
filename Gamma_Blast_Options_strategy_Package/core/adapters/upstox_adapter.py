"""
Upstox API v2 Broker Adapter
[GAMMA_BLAST_CLIENT_DISTRIBUTION]

Provider: Upstox (RKSV Securities)
Documentation: https://upstox.com/developer/api-documentation/
Cost: Free for basic API
Token Validity: 1 Trading Day (expires 03:30 AM)
"""

import os
import logging
import requests
from typing import Dict, List, Any, Optional
from core.adapters.base_router import AbstractBrokerRouter

logger = logging.getLogger("upstox_adapter")

class UpstoxAdapter(AbstractBrokerRouter):
    BASE_URL = "https://api.upstox.com/v2"

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__("UPSTOX", config)
        self.api_key = self.config.get("api_key") or os.getenv("UPSTOX_API_KEY", "")
        self.api_secret = self.config.get("api_secret") or os.getenv("UPSTOX_API_SECRET", "")
        self.access_token = self.config.get("access_token") or os.getenv("UPSTOX_ACCESS_TOKEN", "")
        self.is_authenticated = bool(self.access_token)

    def authenticate(self, client_id: str = "", access_token: str = "", **kwargs) -> bool:
        if access_token:
            self.access_token = access_token
            self.is_authenticated = True
        return self.is_authenticated

    def _get_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/json"
        }

    def get_quote(self, symbol: str, security_id: Optional[str] = None) -> Dict[str, Any]:
        if not self.is_authenticated:
            return {"symbol": symbol, "ltp": 0.0, "source": "UPSTOX_UNAUTH"}
        inst_key = f"NSE_EQ|{symbol}"
        url = f"{self.BASE_URL}/market-quote/ltp?instrument_key={inst_key}"
        try:
            res = requests.get(url, headers=self._get_headers(), timeout=4)
            if res.status_code == 200:
                data = res.json().get("data", {})
                sec = data.get(f"NSE_EQ:{symbol}", {})
                return {
                    "symbol": symbol,
                    "ltp": float(sec.get("last_price", 0.0)),
                    "source": "UPSTOX"
                }
        except Exception as e:
            logger.error(f"[UPSTOX] Quote error for {symbol}: {e}")
    def get_all_fno_quotes(self, symbols: Optional[List[str]] = None) -> Dict[str, Any]:
        """Fetches live quotes for all F&O underlyings via Upstox API v2 multi-instrument endpoint."""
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
        chunk_size = 100
        for i in range(0, len(symbols), chunk_size):
            chunk = symbols[i:i + chunk_size]
            keys_param = ",".join([f"NSE_EQ|{s}" for s in chunk])
            url = f"{self.BASE_URL}/market-quote/ltp?instrument_key={keys_param}"
            try:
                res = requests.get(url, headers=self._get_headers(), timeout=5)
                if res.status_code == 200:
                    data = res.json().get("data", {})
                    for k, val in data.items():
                        sym = k.replace("NSE_EQ:", "").replace("NSE_EQ|", "")
                        out[sym] = {
                            "symbol": sym,
                            "ltp": float(val.get("last_price", 0.0)),
                            "source": "UPSTOX_LIVE"
                        }
                else:
                    logger.warning(f"[UPSTOX] Batch quote returned status {res.status_code}")
            except Exception as e:
                logger.error(f"[UPSTOX] Batch quote error: {e}")

        if not out:
            return self._get_offline_fallback_quotes()
        return out

    def get_option_chain(self, symbol: str) -> Dict[str, Any]:
        return {}
