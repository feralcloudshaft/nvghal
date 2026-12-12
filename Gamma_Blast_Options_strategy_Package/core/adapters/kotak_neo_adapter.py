# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""
Kotak Neo API v2 Broker Adapter
[GAMMA_BLAST_CLIENT_DISTRIBUTION]

Provider: Kotak Securities
Documentation: https://www.kotaksecurities.com/trade-api/
Cost: Free with Trade Free Youth / Trade Free plans
Token Validity: 24 Hours
"""

import os
import logging
import requests
from typing import Dict, List, Any, Optional
from core.adapters.base_router import AbstractBrokerRouter

logger = logging.getLogger("kotak_neo_adapter")

class KotakNeoAdapter(AbstractBrokerRouter):
    BASE_URL = "https://gw-napi.kotaksecurities.com"

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__("KOTAK_NEO", config)
        self.consumer_key = self.config.get("consumer_key") or os.getenv("KOTAK_CONSUMER_KEY", "")
        self.consumer_secret = self.config.get("consumer_secret") or os.getenv("KOTAK_CONSUMER_SECRET", "")
        self.mobile = self.config.get("mobile") or os.getenv("KOTAK_MOBILE_NUMBER", "")
        self.password = self.config.get("password") or os.getenv("KOTAK_PASSWORD", "")
        self.mpin = self.config.get("mpin") or os.getenv("KOTAK_MPIN", "")
        self.access_token = self.config.get("access_token") or os.getenv("KOTAK_ACCESS_TOKEN", "")
        self.is_authenticated = bool(self.access_token)

    def authenticate(self, client_id: str = "", access_token: str = "", **kwargs) -> bool:
        if access_token:
            self.access_token = access_token
            self.is_authenticated = True
            return True
        # If credentials provided, attempt session generation
        if self.consumer_key and self.consumer_secret and self.mobile and self.password and self.mpin:
            try:
                # Neo API token handshake
                url = f"{self.BASE_URL}/token"
                headers = {"Authorization": f"Basic {self.consumer_key}:{self.consumer_secret}"}
                payload = {"grant_type": "client_credentials"}
                res = requests.post(url, headers=headers, data=payload, timeout=5)
                if res.status_code == 200:
                    token_data = res.json()
                    self.access_token = token_data.get("access_token", "")
                    self.is_authenticated = True
                    logger.info("[KOTAK_NEO] Session token generated successfully.")
                    return True
            except Exception as e:
                logger.error(f"[KOTAK_NEO] Auth failed: {e}")
        return self.is_authenticated

    def get_quote(self, symbol: str, security_id: Optional[str] = None) -> Dict[str, Any]:
        if not self.is_authenticated:
            return {"symbol": symbol, "ltp": 0.0, "source": "KOTAK_UNAUTH"}
        url = f"{self.BASE_URL}/Orders/2.0/quick/user/quotes"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "neo-fin-key": "neotradeapi"
        }
        try:
            res = requests.get(url, headers=headers, params={"symbol": symbol}, timeout=4)
            if res.status_code == 200:
                data = res.json().get("data", {})
                return {
                    "symbol": symbol,
                    "ltp": float(data.get("lastPrice", 0.0)),
                    "source": "KOTAK_NEO"
                }
        except Exception as e:
            logger.error(f"[KOTAK_NEO] Quote error for {symbol}: {e}")
        return {"symbol": symbol, "ltp": 0.0, "source": "KOTAK_NEO"}

    def get_option_chain(self, symbol: str) -> Dict[str, Any]:
        return {}
