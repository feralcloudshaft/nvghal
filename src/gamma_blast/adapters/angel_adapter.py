# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""
Angel One SmartAPI Broker Adapter
[GAMMA_BLAST_v1.4_EXTENSIONS]
"""

from typing import Dict, List, Any, Optional
import uuid
import time
from .base_router import AbstractBrokerRouter

class AngelSmartAdapter(AbstractBrokerRouter):
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__("Angel One SmartAPI", config)
        self.client_code = self.config.get("client_code", self.config.get("api_key", ""))
        self.jwt_token = self.config.get("jwt_token", self.config.get("access_token", ""))
        self.order_book: Dict[str, Dict[str, Any]] = {}
        if self.client_code and self.jwt_token:
            self.is_authenticated = True

    def authenticate(self, client_id: str = "", access_token: str = "", **kwargs) -> bool:
        c = client_id or self.config.get("client_code", self.config.get("api_key", ""))
        t = access_token or self.config.get("jwt_token", self.config.get("access_token", ""))
        self.client_code = c
        self.jwt_token = t
        self.is_authenticated = bool(c or t)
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
        order_id = f"ANGEL_{uuid.uuid4().hex[:10].upper()}"
        angel_payload = {
            "variety": "NORMAL",
            "tradingsymbol": symbol,
            "symboltoken": str(security_id),
            "transactiontype": transaction_type.upper(),
            "exchange": "NFO",
            "ordertype": "LIMIT",
            "producttype": "INTRADAY" if product_type == "INTRADAY" else "CARRYFORWARD",
            "duration": "DAY",
            "price": str(limit_price),
            "quantity": str(quantity)
        }
        record = {
            "order_id": order_id,
            "broker": "ANGEL_ONE",
            "symbol": symbol,
            "status": "OPEN",
            "pending_price": limit_price,
            "fill_price": None,
            "quantity": quantity,
            "payload": angel_payload,
            "placed_at": time.time()
        }
        self.order_book[order_id] = record
        return {"status": "SUCCESS", "order_id": order_id, "angel_payload": angel_payload}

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
        sl_order_id = f"ANGEL_SL_{uuid.uuid4().hex[:8].upper()}"
        tgt_order_id = f"ANGEL_TGT_{uuid.uuid4().hex[:8].upper()}"
        
        sl_leg = {
            "order_id": sl_order_id,
            "symboltoken": str(security_id),
            "transactiontype": "SELL",
            "ordertype": "STOPLOSS_MARKET",
            "triggerprice": str(sl_val),
            "quantity": str(quantity),
            "status": "PENDING"
        }
        tgt_leg = {
            "order_id": tgt_order_id,
            "symboltoken": str(security_id),
            "transactiontype": "SELL",
            "ordertype": "LIMIT",
            "price": str(tgt_val),
            "quantity": str(quantity),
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
