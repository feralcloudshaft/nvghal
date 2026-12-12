"""
Broker Router Factory
[GAMMA_BLAST_v1.4_EXTENSIONS]
"""

from typing import Dict, Any, Optional
from .base_router import AbstractBrokerRouter
from .dhan_adapter import DhanAdapter
from .zerodha_adapter import ZerodhaKiteAdapter
from .angel_adapter import AngelSmartAdapter
from .upstox_adapter import UpstoxAdapter
from .fyers_adapter import FyersAdapter

ROUTER_REGISTRY = {
    "dhan": DhanAdapter,
    "dhanhq": DhanAdapter,
    "zerodha": ZerodhaKiteAdapter,
    "kite": ZerodhaKiteAdapter,
    "angel": AngelSmartAdapter,
    "angelone": AngelSmartAdapter,
    "upstox": UpstoxAdapter,
    "fyers": FyersAdapter
}

def get_broker_router(broker_name: str = "dhan", config: Optional[Dict[str, Any]] = None) -> AbstractBrokerRouter:
    """
    Factory function returning the appropriate broker gateway adapter.
    Defaults to DhanHQ if broker_name is unrecognized.
    """
    key = str(broker_name).strip().lower()
    adapter_cls = ROUTER_REGISTRY.get(key, DhanAdapter)
    return adapter_cls(config)
