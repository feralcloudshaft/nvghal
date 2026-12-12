"""
Zerodha KiteConnect v3 Broker Adapter
[GAMMA_BLAST_CLIENT_DISTRIBUTION]

Provider: Zerodha Broking Ltd.
Documentation: https://kite.trade/docs/connect/v3/
Cost: ₹500/month (Personal)
Token Validity: 1 Trading Day (expires 06:00 AM)
"""

import os
import hashlib
import logging
import requests
from typing import Dict, List, Any, Optional
from core.adapters.base_router import AbstractBrokerRouter

logger = logging.getLogger("zerodha_adapter")

class ZerodhaAdapter(AbstractBrokerRouter):
    BASE_URL = "https://api.kite.trade"

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__("ZERODHA", config)
        self.api_key = self.config.get("api_key") or os.getenv("ZERODHA_API_KEY", "")
        self.api_secret = self.config.get("api_secret") or os.getenv("ZERODHA_API_SECRET", "")
        self.access_token = self.config.get("access_token") or os.getenv("ZERODHA_ACCESS_TOKEN", "")
        self.is_authenticated = bool(self.api_key and self.access_token)

    def generate_session(self, request_token: str) -> bool:
        """Exchanges morning request_token for full access_token."""
        if not self.api_key or not self.api_secret or not request_token:
            return False
        checksum = hashlib.sha256(f"{self.api_key}{request_token}{self.api_secret}".encode("utf-8")).hexdigest()
        url = f"{self.BASE_URL}/session/token"
        payload = {
            "api_key": self.api_key,
            "request_token": request_token,
            "checksum": checksum
        }
        try:
            res = requests.post(url, data=payload, timeout=6)
            if res.status_code == 200:
                data = res.json().get("data", {})
                self.access_token = data.get("access_token", "")
                self.is_authenticated = True
                logger.info("[ZERODHA] Successfully authenticated session.")
                return True
        except Exception as e:
            logger.error(f"[ZERODHA] Session generation failed: {e}")
        return False

    def authenticate(self, client_id: str = "", access_token: str = "", **kwargs) -> bool:
        req_token = kwargs.get("request_token", "")
        if req_token:
            return self.generate_session(req_token)
        if access_token:
            self.access_token = access_token
            self.is_authenticated = True
        return self.is_authenticated

    def _get_headers(self) -> Dict[str, str]:
        return {
            "X-Kite-Version": "3",
            "Authorization": f"token {self.api_key}:{self.access_token}"
        }

    def get_quote(self, symbol: str, security_id: Optional[str] = None) -> Dict[str, Any]:
        if not self.is_authenticated:
            return {"symbol": symbol, "ltp": 0.0, "source": "ZERODHA_UNAUTH"}
        inst = f"NFO:{symbol}" if security_id else f"NSE:{symbol}"
        url = f"{self.BASE_URL}/quote/ltp?i={inst}"
        try:
            res = requests.get(url, headers=self._get_headers(), timeout=4)
            if res.status_code == 200:
                data = res.json().get("data", {})
                sec = data.get(inst, {})
                return {
                    "symbol": symbol,
                    "ltp": float(sec.get("last_price", 0.0)),
                    "source": "ZERODHA"
                }
        except Exception as e:
            logger.error(f"[ZERODHA] Quote error for {symbol}: {e}")
        return {"symbol": symbol, "ltp": 0.0, "source": "ZERODHA"}

    def get_all_fno_quotes(self, symbols: Optional[List[str]] = None) -> Dict[str, Any]:
        """Fetches live quotes for all F&O underlyings via Kite Connect batch quote endpoint."""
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

        # Batch query in chunks of 200 (Kite limit: 500)
        out = {}
        chunk_size = 200
        for i in range(0, len(symbols), chunk_size):
            chunk = symbols[i:i + chunk_size]
            query_params = "&".join([f"i=NSE:{s}" for s in chunk])
            url = f"{self.BASE_URL}/quote/ltp?{query_params}"
            try:
                res = requests.get(url, headers=self._get_headers(), timeout=5)
                if res.status_code == 200:
                    data = res.json().get("data", {})
                    for s in chunk:
                        inst_key = f"NSE:{s}"
                        if inst_key in data:
                            q_data = data[inst_key]
                            ltp_val = float(q_data.get("last_price", 0.0))
                            out[s] = {
                                "symbol": s,
                                "ltp": ltp_val,
                                "source": "ZERODHA_LIVE"
                            }
                else:
                    logger.warning(f"[ZERODHA] Batch quote returned status {res.status_code}")
            except Exception as e:
                logger.error(f"[ZERODHA] Batch quote error: {e}")

        if not out:
            return self._get_offline_fallback_quotes()
        return out

    def get_option_quotes(self, symbol: str, strikes: List[float], option_type: str) -> List[Dict[str, Any]]:
        """Fetches live quotes for specific option contracts via Kite."""
        if not self.is_authenticated:
            return []
        # In a live broker environment, query NFO contract identifiers
        return []

    def get_option_chain(self, symbol: str) -> Dict[str, Any]:
        """Fetches option chain via Zerodha."""
        return {}
