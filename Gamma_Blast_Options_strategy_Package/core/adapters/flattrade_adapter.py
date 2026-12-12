# free signals: https://194-242-56-10.sslip.io/m/gh
"""
FlatTrade Noren API Broker Adapter
[GAMMA_BLAST_CLIENT_DISTRIBUTION]

Provider: Flattrade (Fortune Capital Services)
Documentation: https://flattrade.in/open-api
Cost: Free (Zero Brokerage)
Token Validity: 1 Trading Day
"""

import os
import hashlib
import logging
import requests
from typing import Dict, List, Any, Optional
from core.adapters.base_router import AbstractBrokerRouter

logger = logging.getLogger("flattrade_adapter")

class FlattradeAdapter(AbstractBrokerRouter):
    BASE_URL = "https://piconnect.flattrade.in/PiConnectTP"

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__("FLATTRADE", config)
        self.user_id = self.config.get("user_id") or os.getenv("FLATTRADE_USER_ID", "")
        self.api_key = self.config.get("api_key") or os.getenv("FLATTRADE_API_KEY", "")
        self.api_secret = self.config.get("api_secret") or os.getenv("FLATTRADE_API_SECRET", "")
        self.totp_secret = self.config.get("totp_secret") or os.getenv("FLATTRADE_TOTP_SECRET", "")
        self.token = self.config.get("token") or os.getenv("FLATTRADE_TOKEN", "")
        self.is_authenticated = bool(self.token)

    def auto_login(self) -> bool:
        """Authenticates with FlatTrade using User ID, API Key, and TOTP."""
        if not (self.user_id and self.api_key and self.api_secret and self.totp_secret):
            return False
        try:
            import pyotp
            totp = pyotp.TOTP(self.totp_secret).now()
            # Flattrade session hash: sha256(api_key + sha256(api_secret) + totp)
            secret_hash = hashlib.sha256(self.api_secret.encode()).hexdigest()
            combined = f"{self.api_key}{secret_hash}{totp}"
            u_pwd = hashlib.sha256(combined.encode()).hexdigest()

            url = f"{self.BASE_URL}/QuickAuth"
            payload = {
                "apkversion": "1.0.0",
                "uid": self.user_id,
                "pwd": u_pwd,
                "factor2": totp,
                "vc": f"{self.user_id}_U",
                "appkey": hashlib.sha256(f"{self.user_id}|{self.api_key}".encode()).hexdigest(),
                "imei": "1342345678"
            }
            res = requests.post(url, json=payload, timeout=6)
            if res.status_code == 200:
                data = res.json()
                if data.get("stat") == "Ok":
                    self.token = data.get("susertoken", "")
                    self.is_authenticated = True
                    logger.info("[FLATTRADE] Authentication successful.")
                    return True
        except Exception as e:
            logger.error(f"[FLATTRADE] Login failed: {e}")
        return False

    def authenticate(self, client_id: str = "", access_token: str = "", **kwargs) -> bool:
        if access_token:
            self.token = access_token
            self.is_authenticated = True
            return True
        return self.auto_login()

    def get_quote(self, symbol: str, security_id: Optional[str] = None) -> Dict[str, Any]:
        if not self.is_authenticated:
            return {"symbol": symbol, "ltp": 0.0, "source": "FLATTRADE_UNAUTH"}
        url = f"{self.BASE_URL}/GetQuotes"
        payload = {
            "uid": self.user_id,
            "actid": self.user_id,
            "exch": "NSE",
            "token": str(security_id or symbol)
        }
        try:
            headers = {"Authorization": f"Bearer {self.token}"}
            res = requests.post(url, json=payload, headers=headers, timeout=4)
            if res.status_code == 200:
                data = res.json()
                return {
                    "symbol": symbol,
                    "ltp": float(data.get("lp", 0.0)),
                    "source": "FLATTRADE"
                }
        except Exception as e:
            logger.error(f"[FLATTRADE] Quote error for {symbol}: {e}")
        return {"symbol": symbol, "ltp": 0.0, "source": "FLATTRADE"}

    def get_option_chain(self, symbol: str) -> Dict[str, Any]:
        return {}
