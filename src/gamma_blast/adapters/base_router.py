"""
Abstract Broker Gateway Interface
[GAMMA_BLAST_v1.4_EXTENSIONS]

Unified Order Routing Interface for Indian Options Execution:
- DhanHQ (OpenAPI v2)
- Zerodha (KiteConnect v3)
- Angel One (SmartAPI v2)
- Upstox (API v2)
- FYERS (API v3)
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional

class AbstractBrokerRouter(ABC):
    """Abstract Base Class for Multi-Broker Order Routing & Portfolio Gateway."""

    def __init__(self, broker_name: str, config: Optional[Dict[str, Any]] = None):
        self.broker_name = broker_name
        self.config = config or {}
        self.is_authenticated = False

    @abstractmethod
    def authenticate(self, client_id: str = "", access_token: str = "", **kwargs) -> bool:
        """Authenticates with the broker gateway."""
        pass

    @abstractmethod
    def get_positions(self) -> List[Dict[str, Any]]:
        """Fetches active open positions."""
        pass

    @abstractmethod
    def place_entry_order(
        self,
        symbol: str,
        security_id: str,
        transaction_type: str, # 'BUY'
        quantity: int,
        limit_price: float,
        product_type: str = "INTRADAY" # or 'MARGIN' / 'NRML'
    ) -> Dict[str, Any]:
        """Places the primary option entry limit order."""
        pass

    @abstractmethod
    def place_bracket_orders(
        self,
        symbol: str,
        security_id: str,
        entry_price: float,
        quantity: int,
        stop_loss_price: Optional[float] = None,
        target_price: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Places corresponding stop-loss and profit target legs."""
        pass


    @abstractmethod
    def cancel_order(self, order_id: str) -> Dict[str, Any]:
        """Cancels a pending order."""
        pass

    def get_status(self) -> Dict[str, Any]:
        """Returns gateway status dictionary."""
        return {
            "broker": self.broker_name,
            "authenticated": self.is_authenticated,
            "active": True
        }
