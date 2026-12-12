# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""
FYERS API v3 Broker Adapter
[GAMMA_BLAST_v1.4_EXTENSIONS]
"""

from typing import Dict, List, Any, Optional
import uuid
import time
from .base_router import AbstractBrokerRouter

class FyersAdapter(AbstractBrokerRouter):
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__("FYERS API v3", config)
        self.app_id = self.config.get("app_id", self.config.get("client_id", ""))
        self.access_token = self.config.get("access_token", "")
        self.order_book: Dict[str, Dict[str, Any]] = {}
        if self.access_token or self.app_id:
            self.is_authenticated = True

    def authenticate(self, client_id: str = "", access_token: str = "", **kwargs) -> bool:
        a = client_id or self.config.get("app_id", self.config.get("client_id", ""))
        t = access_token or self.config.get("access_token", "")
        self.app_id = a
        self.access_token = t
        self.is_authenticated = bool(a or t)
        return self.is_authenticated


    def get_positions(self) -> List[Dict[str, Any]]:
        return [o for o in self.order_book.values() if o.get("status") in ("OPEN", "COMPLETE")]

    def place_entry_order(
        self,
        symbol: str,
        security_id: str,
        transaction_type: str,
        quantity: int,
        limit_price: float,
        product_type: str = "INTRADAY"
    ) -> Dict[str, Any]:
        order_id = f"FYERS_{uuid.uuid4().hex[:10].upper()}"
        fyers_payload = {
            "symbol": symbol,
            "qty": quantity,
            "type": 1, # Limit order
            "side": 1 if transaction_type.upper() == "BUY" else -1,
            "productType": "INTRADAY" if product_type == "INTRADAY" else "MARGIN",
            "limitPrice": limit_price,
            "stopPrice": 0.0,
            "validity": "DAY",
            "disclosedQty": 0,
            "offlineOrder": False
        }
        record = {
            "order_id": order_id,
            "broker": "FYERS",
            "symbol": symbol,
            "status": "OPEN",
            "pending_price": limit_price,
            "fill_price": None,
            "quantity": quantity,
            "payload": fyers_payload,
            "placed_at": time.time()
        }
        self.order_book[order_id] = record
        return {"status": "SUCCESS", "order_id": order_id, "fyers_payload": fyers_payload}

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
        sl_val = stop_loss_price if stop_loss_price is not None else kwargs.get("stop_loss", round(entry_price * 0.75, 2))
        tgt_val = target_price if target_price is not None else kwargs.get("target_1", kwargs.get("target", round(entry_price * 1.40, 2)))
        sl_order_id = f"FYERS_SL_{uuid.uuid4().hex[:8].upper()}"
        tgt_order_id = f"FYERS_TGT_{uuid.uuid4().hex[:8].upper()}"
        
        sl_leg = {
            "order_id": sl_order_id,
            "symbol": symbol,
            "qty": quantity,
            "type": 3, # Stop loss market
            "side": -1, # Sell
            "stopPrice": sl_val,
            "status": "PENDING"
        }
        tgt_leg = {
            "order_id": tgt_order_id,
            "symbol": symbol,
            "qty": quantity,
            "type": 1, # Limit
            "side": -1, # Sell
            "limitPrice": tgt_val,
            "status": "PENDING"
        }

        self.order_book[sl_order_id] = sl_leg
        self.order_book[tgt_order_id] = tgt_leg
        return {
            "success": True,
            "status": "SUCCESS",
            "stop_loss_order_id": sl_order_id,
            "target_1_order_id": tgt_order_id,
            "bracket_legs": [sl_leg, tgt_leg]
        }


    def cancel_order(self, order_id: str) -> Dict[str, Any]:
        if order_id in self.order_book:
            self.order_book[order_id]["status"] = "CANCELLED"
            return {"status": "SUCCESS", "order_id": order_id, "message": "Order cancelled"}
        return {"status": "FAILED", "reason": "Order not found"}
