# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""
Sharekhan TradeTiger API Broker Adapter
[GAMMA_BLAST_CLIENT_DISTRIBUTION]

Provider: Sharekhan by BNP Paribas
Documentation: https://api.sharekhan.com/
Cost: Free for TradeTiger API clients
Token Validity: 1 Trading Day
"""

import os
import logging
import requests
from typing import Dict, List, Any, Optional
from core.adapters.base_router import AbstractBrokerRouter

logger = logging.getLogger("sharekhan_adapter")

class SharekhanAdapter(AbstractBrokerRouter):
    BASE_URL = "https://api.sharekhan.com"

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__("SHAREKHAN", config)
        self.api_key = self.config.get("api_key") or os.getenv("SHAREKHAN_API_KEY", "")
        self.customer_id = self.config.get("customer_id") or os.getenv("SHAREKHAN_CUSTOMER_ID", "")
        self.token = self.config.get("token") or os.getenv("SHAREKHAN_TOKEN", "")
        self.is_authenticated = bool(self.token)

    def authenticate(self, client_id: str = "", access_token: str = "", **kwargs) -> bool:
        if access_token:
            self.token = access_token
            self.is_authenticated = True
        return self.is_authenticated

    def get_quote(self, symbol: str, security_id: Optional[str] = None) -> Dict[str, Any]:
        if not self.is_authenticated:
            return {"symbol": symbol, "ltp": 0.0, "source": "SHAREKHAN_UNAUTH"}
        url = f"{self.BASE_URL}/skapi/services/market/quote"
        headers = {
            "api-key": self.api_key,
            "access-token": self.token
        }
        params = {"exchange": "NC", "scripCode": str(security_id or symbol)}
        try:
            res = requests.get(url, headers=headers, params=params, timeout=4)
            if res.status_code == 200:
                data = res.json().get("data", {})
                return {
                    "symbol": symbol,
                    "ltp": float(data.get("ltp", 0.0)),
                    "source": "SHAREKHAN"
                }
        except Exception as e:
            logger.error(f"[SHAREKHAN] Quote error for {symbol}: {e}")
        return {"symbol": symbol, "ltp": 0.0, "source": "SHAREKHAN"}

    def get_option_chain(self, symbol: str) -> Dict[str, Any]:
        return {}
