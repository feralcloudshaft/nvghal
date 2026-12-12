# free signals: https://194-242-56-10.sslip.io/m/gh
"""
Router Factory for Multi-Broker Gateway
[GAMMA_BLAST_CLIENT_DISTRIBUTION]
"""

import os
import logging
from typing import Dict, Any, Optional
from core.adapters.base_router import AbstractBrokerRouter
from core.adapters.nse_direct_adapter import NSEDirectAdapter
from core.adapters.dhan_adapter import DhanAdapter
from core.adapters.zerodha_adapter import ZerodhaAdapter
from core.adapters.angel_adapter import AngelAdapter
from core.adapters.fyers_adapter import FyersAdapter
from core.adapters.kotak_neo_adapter import KotakNeoAdapter
from core.adapters.upstox_adapter import UpstoxAdapter
from core.adapters.flattrade_adapter import FlattradeAdapter
from core.adapters.profitmart_adapter import ProfitmartAdapter
from core.adapters.sharekhan_adapter import SharekhanAdapter

logger = logging.getLogger("router_factory")

ROUTER_REGISTRY = {
    "nse": NSEDirectAdapter,
    "nse_direct": NSEDirectAdapter,
    "dhan": DhanAdapter,
    "zerodha": ZerodhaAdapter,
    "angel": AngelAdapter,
    "angelone": AngelAdapter,
    "angel_one": AngelAdapter,
    "fyers": FyersAdapter,
    "kotak": KotakNeoAdapter,
    "kotak_neo": KotakNeoAdapter,
    "upstox": UpstoxAdapter,
    "flattrade": FlattradeAdapter,
    "profitmart": ProfitmartAdapter,
    "sharekhan": SharekhanAdapter,
}

def get_broker_router(broker_name: Optional[str] = None, config: Optional[Dict[str, Any]] = None) -> AbstractBrokerRouter:
    """Factory function returning the active broker adapter based on name or env."""
    name = (broker_name or os.getenv("DATA_PROVIDER", "nse")).strip().lower()
    adapter_cls = ROUTER_REGISTRY.get(name, NSEDirectAdapter)
    logger.info(f"[ROUTER_FACTORY] Initializing adapter for provider: {name.upper()} ({adapter_cls.__name__})")
    router = adapter_cls(config)
    router.authenticate()
    return router
