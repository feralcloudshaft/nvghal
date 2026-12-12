# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""
Profitmart XTS API Broker Adapter
[GAMMA_BLAST_CLIENT_DISTRIBUTION]

Provider: Profitmart Securities
Documentation: Symphony Fintech XTS API
Cost: Broker nominal plan
Token Validity: 24 Hours
"""

import os
import logging
import requests
from typing import Dict, List, Any, Optional
from core.adapters.base_router import AbstractBrokerRouter

logger = logging.getLogger("profitmart_adapter")

class ProfitmartAdapter(AbstractBrokerRouter):
    BASE_URL = "https://trade.profitmart.in/apimarketdata"

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__("PROFITMART", config)
        self.app_key = self.config.get("app_key") or os.getenv("PROFITMART_APP_KEY", "")
        self.secret_key = self.config.get("secret_key") or os.getenv("PROFITMART_SECRET_KEY", "")
        self.token = self.config.get("token") or os.getenv("PROFITMART_TOKEN", "")
        self.is_authenticated = bool(self.token)

    def login(self) -> bool:
        """Authenticates with Profitmart XTS API using App Key and Secret."""
        if not (self.app_key and self.secret_key):
            return False
        url = f"{self.BASE_URL}/auth/login"
        payload = {
            "secretKey": self.secret_key,
            "appKey": self.app_key,
            "source": "WebAPI"
        }
        try:
            res = requests.post(url, json=payload, timeout=6)
            if res.status_code == 200:
                data = res.json().get("result", {})
                self.token = data.get("token", "")
                self.is_authenticated = True
                logger.info("[PROFITMART] XTS login successful.")
                return True
        except Exception as e:
            logger.error(f"[PROFITMART] Login failed: {e}")
        return False

    def authenticate(self, client_id: str = "", access_token: str = "", **kwargs) -> bool:
        if access_token:
            self.token = access_token
            self.is_authenticated = True
            return True
        return self.login()

    def get_quote(self, symbol: str, security_id: Optional[str] = None) -> Dict[str, Any]:
        if not self.is_authenticated:
            return {"symbol": symbol, "ltp": 0.0, "source": "PROFITMART_UNAUTH"}
        url = f"{self.BASE_URL}/instruments/quotes"
        headers = {"Authorization": self.token}
        payload = {
            "instruments": [{"exchangeSegment": 1, "exchangeInstrumentID": int(security_id or 22)}]
        }
        try:
            res = requests.post(url, headers=headers, json=payload, timeout=4)
            if res.status_code == 200:
                data = res.json().get("result", {}).get("quotesList", [])
                if data:
                    touchline = data[0].get("Touchline", {})
                    return {
                        "symbol": symbol,
                        "ltp": float(touchline.get("LastTradedPrice", 0.0)),
                        "source": "PROFITMART"
                    }
        except Exception as e:
            logger.error(f"[PROFITMART] Quote error for {symbol}: {e}")
        return {"symbol": symbol, "ltp": 0.0, "source": "PROFITMART"}

    def get_option_chain(self, symbol: str) -> Dict[str, Any]:
        return {}
