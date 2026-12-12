# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""
Abstract Broker Gateway Interface
[GAMMA_BLAST_CLIENT_DISTRIBUTION]

Unified Order Routing & Market Data Interface for Indian Brokers:
- Direct NSE Endpoints (Zero login, public quotes)
- DhanHQ (OpenAPI v2)
- Zerodha (KiteConnect v3)
- Angel One (SmartAPI v2)
- FYERS (API v3)
- Kotak Neo (Neo API)
- Upstox (API v2)
- FlatTrade (Noren API)
- Profitmart (XTS API)
- Sharekhan (TradeTiger API)
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional

class AbstractBrokerRouter(ABC):
    """Abstract Base Class for Multi-Broker Order Routing & Market Data Gateway."""

    def __init__(self, broker_name: str, config: Optional[Dict[str, Any]] = None):
        self.broker_name = broker_name
        self.config = config or {}
        self.is_authenticated = False

    @abstractmethod
    def authenticate(self, client_id: str = "", access_token: str = "", **kwargs) -> bool:
        """Authenticates with the broker gateway."""
        pass

    @abstractmethod
    def get_quote(self, symbol: str, security_id: Optional[str] = None) -> Dict[str, Any]:
        """Fetches live market quote for an underlying or option contract."""
        pass

    @abstractmethod
    def get_option_chain(self, symbol: str) -> Dict[str, Any]:
        """Fetches live option chain (strikes, LTP, OI, volume, IV)."""
        pass

    def get_all_fno_quotes(self, symbols: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Fetches live market quotes for all F&O underlyings in batch mode.
        Default implementation falls back to offline SQLite candles if unauthenticated.
        """
        return self._get_offline_fallback_quotes()

    def get_option_quotes(self, symbol: str, strikes: List[float], option_type: str) -> List[Dict[str, Any]]:
        """
        Fetches live quotes for specific option strikes.
        """
        return []

    def get_positions(self) -> List[Dict[str, Any]]:
        """Fetches active open positions."""
        return []

    def place_entry_order(
        self,
        symbol: str,
        security_id: str,
        transaction_type: str,
        quantity: int,
        limit_price: float,
        product_type: str = "INTRADAY"
    ) -> Dict[str, Any]:
        """Places primary option order."""
        return {"status": "NOT_IMPLEMENTED", "broker": self.broker_name}

    def cancel_order(self, order_id: str) -> Dict[str, Any]:
        """Cancels a pending order."""
        return {"status": "NOT_IMPLEMENTED", "broker": self.broker_name}

    def get_status(self) -> Dict[str, Any]:
        """Returns gateway status dictionary."""
        return {
            "broker": self.broker_name,
            "authenticated": self.is_authenticated,
            "active": True,
            "feed_mode": "LIVE_BROKER_FEED" if self.is_authenticated else "FALLBACK_DATAPROVIDER"
        }

    def get_feed_status(self) -> Dict[str, Any]:
        """Returns live feed diagnostics including latency and provider name."""
        return {
            "provider": self.broker_name,
            "is_authenticated": self.is_authenticated,
            "feed_source": f"{self.broker_name}_API_LIVE" if self.is_authenticated else "NSE_DIRECT_FALLBACK",
            "status": "LIVE" if self.is_authenticated else "FALLBACK"
        }

    def _get_offline_fallback_quotes(self) -> Dict[str, Any]:
        """Shared fallback loading authentic EOD candles from local SQLite database."""
        from pathlib import Path
        import sqlite3
        db_path = Path(__file__).resolve().parents[2] / "data" / "fno_daily_candles.sqlite3"
        if not db_path.exists():
            return {}
        try:
            conn = sqlite3.connect(db_path)
            cur = conn.cursor()
            q = """
            SELECT i.symbol, c.close, c.open, c.high, c.low, c.volume
            FROM instruments i
            JOIN candles c ON i.id = c.instrument_id
            WHERE c.timeframe = '1d'
            GROUP BY i.symbol
            HAVING c.timestamp = max(c.timestamp);
            """
            cur.execute(q)
            rows = cur.fetchall()
            conn.close()
            out = {}
            for r in rows:
                sym, close_p, open_p, high_p, low_p, vol = r
                chg = round(((close_p - open_p) / open_p) * 100.0, 2) if open_p > 0 else 0.0
                out[sym] = {
                    "symbol": sym,
                    "ltp": float(close_p),
                    "open": float(open_p),
                    "high": float(high_p),
                    "low": float(low_p),
                    "close": float(close_p),
                    "change_pct": chg,
                    "volume": int(vol),
                    "source": f"{self.broker_name}_SQLITE_FALLBACK"
                }
            return out
        except Exception:
            return {}
