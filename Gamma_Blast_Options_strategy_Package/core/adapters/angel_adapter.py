# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""
Angel One SmartAPI v2 Broker Adapter
[GAMMA_BLAST_CLIENT_DISTRIBUTION]

Provider: Angel One Ltd.
Documentation: https://smartapi.angelbroking.com/docs
Cost: Free
Token Validity: 24 Hours
Zero-Touch Automation: Automated JWT generation via pyotp and MPIN
"""

import os
import logging
import requests
from typing import Dict, List, Any, Optional
from core.adapters.base_router import AbstractBrokerRouter

logger = logging.getLogger("angel_adapter")

class AngelAdapter(AbstractBrokerRouter):
    BASE_URL = "https://apiconnect.angelbroking.com"

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__("ANGEL_ONE", config)
        self.api_key = self.config.get("api_key") or os.getenv("ANGEL_API_KEY", "")
        self.client_code = self.config.get("client_code") or os.getenv("ANGEL_CLIENT_CODE", "")
        self.pin = self.config.get("pin") or os.getenv("ANGEL_PIN", "")
        self.totp_secret = self.config.get("totp_secret") or os.getenv("ANGEL_TOTP_SECRET", "")
        self.jwt_token = self.config.get("jwt_token") or os.getenv("ANGEL_JWT_TOKEN", "")
        self.feed_token = ""
        self.is_authenticated = bool(self.jwt_token)

    def auto_login(self) -> bool:
        """Automated Zero-Touch Login via MPIN + TOTP."""
        if not (self.api_key and self.client_code and self.pin and self.totp_secret):
            return False
        try:
            import pyotp
            totp = pyotp.TOTP(self.totp_secret).now()
            url = f"{self.BASE_URL}/rest/auth/partner/v1/loginByPassword"
            payload = {
                "clientcode": self.client_code,
                "password": str(self.pin),
                "totp": totp
            }
            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json",
                "X-UserType": "USER",
                "X-SourceID": "WEB",
                "X-ClientLocalIP": "127.0.0.1",
                "X-ClientPublicIP": "106.193.147.98",
                "X-MACAddress": "fe80::216e:6507:4bfe:200",
                "X-PrivateKey": self.api_key
            }
            res = requests.post(url, headers=headers, json=payload, timeout=6)
            if res.status_code == 200:
                data = res.json().get("data", {})
                self.jwt_token = data.get("jwtToken", "")
                self.feed_token = data.get("feedToken", "")
                self.is_authenticated = True
                logger.info("[ANGEL_ONE] Auto-login successful via TOTP.")
                return True
            else:
                logger.warning(f"[ANGEL_ONE] Login failed status {res.status_code}: {res.text}")
        except Exception as e:
            logger.error(f"[ANGEL_ONE] Auto-login exception: {e}")
        return False

    def authenticate(self, client_id: str = "", access_token: str = "", **kwargs) -> bool:
        if access_token:
            self.jwt_token = access_token
            self.is_authenticated = True
            return True
        return self.auto_login()

    def _get_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.jwt_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-UserType": "USER",
            "X-SourceID": "WEB",
            "X-PrivateKey": self.api_key
        }

    def get_quote(self, symbol: str, security_id: Optional[str] = None) -> Dict[str, Any]:
        if not self.is_authenticated:
            return {"symbol": symbol, "ltp": 0.0, "source": "ANGEL_UNAUTH"}
        url = f"{self.BASE_URL}/rest/secure/angelbroking/market/v1/quote"
        payload = {
            "mode": "LTP",
            "exchangeTokens": {"NSE": [str(security_id or symbol)]}
        }
        try:
            res = requests.post(url, headers=self._get_headers(), json=payload, timeout=4)
            if res.status_code == 200:
                data = res.json().get("data", {})
                fetched = data.get("fetched", [])
                if fetched:
                    return {
                        "symbol": symbol,
                        "ltp": float(fetched[0].get("ltp", 0.0)),
                        "source": "ANGEL_ONE"
                    }
        except Exception as e:
            logger.error(f"[ANGEL_ONE] Quote error for {symbol}: {e}")
        return {"symbol": symbol, "ltp": 0.0, "source": "ANGEL_ONE"}

    def get_all_fno_quotes(self, symbols: Optional[List[str]] = None) -> Dict[str, Any]:
        """Fetches live quotes for all F&O underlyings via Angel One SmartAPI batch quote."""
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
        tokens = [str(v) for k, v in token_map.items() if (not symbols or k in symbols)]

        out = {}
        chunk_size = 50
        url = f"{self.BASE_URL}/rest/secure/angelbroking/market/v1/quote"

        for i in range(0, len(tokens), chunk_size):
            chunk = tokens[i:i + chunk_size]
            payload = {
                "mode": "LTP",
                "exchangeTokens": {"NSE": chunk}
            }
            try:
                res = requests.post(url, headers=self._get_headers(), json=payload, timeout=5)
                if res.status_code == 200:
                    data = res.json().get("data", {})
                    for item in data.get("fetched", []):
                        tok = str(item.get("token", ""))
                        sym = id_to_sym.get(tok)
                        if sym:
                            out[sym] = {
                                "symbol": sym,
                                "ltp": float(item.get("ltp", 0.0)),
                                "source": "ANGEL_ONE_LIVE"
                            }
                else:
                    logger.warning(f"[ANGEL_ONE] Batch quote returned status {res.status_code}")
            except Exception as e:
                logger.error(f"[ANGEL_ONE] Batch quote error: {e}")

        if not out:
            return self._get_offline_fallback_quotes()
        return out

    def get_option_chain(self, symbol: str) -> Dict[str, Any]:
        return {}
