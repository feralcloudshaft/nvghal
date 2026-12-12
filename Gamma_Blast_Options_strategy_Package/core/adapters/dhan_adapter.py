"""
DhanHQ OpenAPI v2 Broker Adapter
[GAMMA_BLAST_CLIENT_DISTRIBUTION]

Provider: Dhan (Raise Financial Services)
Documentation: https://dhanhq.co/docs/
Cost: Free
Token Validity: 30 Days
"""

import os
import uuid
import time
import requests
import logging
from typing import Dict, List, Any, Optional
from core.adapters.base_router import AbstractBrokerRouter

logger = logging.getLogger("dhan_adapter")

class DhanAdapter(AbstractBrokerRouter):
    BASE_URL = "https://api.dhan.co/v2"

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__("DHAN", config)
        self.client_id = self.config.get("client_id") or os.getenv("DHAN_CLIENT_ID", "")
        self.access_token = self.config.get("access_token") or os.getenv("DHAN_ACCESS_TOKEN", "")
        self.is_authenticated = bool(self.client_id and self.access_token)

    def authenticate(self, client_id: str = "", access_token: str = "", **kwargs) -> bool:
        if client_id:
            self.client_id = client_id
        if access_token:
            self.access_token = access_token
        self.is_authenticated = bool(self.client_id and self.access_token)
        return self.is_authenticated

    def _get_headers(self) -> Dict[str, str]:
        return {
            "access-token": self.access_token,
            "client-id": self.client_id,
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

    def get_quote(self, symbol: str, security_id: Optional[str] = None) -> Dict[str, Any]:
        """Fetches LTP quote via Dhan Market Feed API."""
        if not self.is_authenticated or not security_id:
            return {"symbol": symbol, "ltp": 0.0, "source": "DHAN_UNAUTH"}
        url = f"{self.BASE_URL}/marketfeed/ltp"
        payload = {"NSE_FNO": [int(security_id)]} if security_id.isdigit() else {}
        try:
            res = requests.post(url, headers=self._get_headers(), json=payload, timeout=4)
            if res.status_code == 200:
                data = res.json().get("data", {})
                sec_data = data.get("NSE_FNO", {}).get(str(security_id), {})
                return {
                    "symbol": symbol,
                    "ltp": float(sec_data.get("last_price", 0.0)),
                    "source": "DHAN"
                }
        except Exception as e:
            logger.error(f"[DHAN] Quote error for {symbol}: {e}")
    def get_all_fno_quotes(self, symbols: Optional[List[str]] = None) -> Dict[str, Any]:
        """Fetches live quotes for all F&O underlyings via Dhan marketfeed/ltp batch endpoint."""
        if not self.is_authenticated:
            return self._get_offline_fallback_quotes()

        from pathlib import Path
        import json
        token_file = Path(__file__).resolve().parents[2] / "data" / "dhan_token_map_cache.json"
        token_map = {}
        if token_file.exists():
            try:
                with open(token_file, "r", encoding="utf-8") as f:
                    token_map = json.load(f)
            except Exception:
                token_map = {}

        if not token_map:
            return self._get_offline_fallback_quotes()

        id_to_sym = {str(v): k for k, v in token_map.items()}
        tokens = [v for k, v in token_map.items() if (not symbols or k in symbols)]

        out = {}
        chunk_size = 90
        url = f"{self.BASE_URL}/marketfeed/ltp"

        for i in range(0, len(tokens), chunk_size):
            chunk = tokens[i:i + chunk_size]
            payload = {"NSE_EQ": chunk}
            try:
                res = requests.post(url, headers=self._get_headers(), json=payload, timeout=5)
                if res.status_code == 200:
                    data = res.json().get("data", {}).get("NSE_EQ", {})
                    for tid_str, item in data.items():
                        sym = id_to_sym.get(tid_str)
                        if sym:
                            out[sym] = {
                                "symbol": sym,
                                "ltp": float(item.get("last_price", 0.0)),
                                "source": "DHAN_LIVE"
                            }
                else:
                    logger.warning(f"[DHAN] Batch LTP returned status {res.status_code}")
            except Exception as e:
                logger.error(f"[DHAN] Batch LTP error: {e}")

        if not out:
            return self._get_offline_fallback_quotes()
        return out

    def get_option_chain(self, symbol: str) -> Dict[str, Any]:
        """Fetches full option chain via Dhan Option Chain API."""
        url = f"{self.BASE_URL}/optionchain"
        payload = {"UnderlyingScrip": symbol}
        try:
            res = requests.post(url, headers=self._get_headers(), json=payload, timeout=5)
            if res.status_code == 200:
                return res.json().get("data", {})
        except Exception as e:
            logger.error(f"[DHAN] Option chain error: {e}")
        return {}
