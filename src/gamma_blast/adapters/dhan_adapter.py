# free signals: https://194-242-56-10.sslip.io/m/gh
"""
DhanHQ OpenAPI v2 Broker Adapter
[GAMMA_BLAST_v1.4_EXTENSIONS]
"""

from typing import Dict, List, Any, Optional
import uuid
import time
from .base_router import AbstractBrokerRouter

class DhanAdapter(AbstractBrokerRouter):
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__("DhanHQ", config)
        self.client_id = self.config.get("client_id", "")
        self.access_token = self.config.get("access_token", "")
        self.order_book: Dict[str, Dict[str, Any]] = {}
        if self.client_id and self.access_token:
            self.is_authenticated = True

    def authenticate(self, client_id: str = "", access_token: str = "", **kwargs) -> bool:
        cid = client_id or self.config.get("client_id", "")
        tok = access_token or self.config.get("access_token", "")
        self.client_id = cid
        self.access_token = tok
        self.is_authenticated = bool(cid or tok)
        return self.is_authenticated


    def get_positions(self) -> List[Dict[str, Any]]:
        # In paper mode or when active, returns order_book open items
        return [o for o in self.order_book.values() if o.get("status") in ("TRANSIT", "TRADED")]

    def place_entry_order(
        self,
        symbol: str,
        security_id: str,
        transaction_type: str,
        quantity: int,
        limit_price: float,
        product_type: str = "INTRADAY"
    ) -> Dict[str, Any]:
        order_id = f"DHAN_{uuid.uuid4().hex[:10].upper()}"
        dhan_payload = {
            "dhanClientId": self.client_id,
            "correlationId": order_id,
            "transactionType": transaction_type.upper(),
            "exchangeSegment": "NSE_FNO",
            "productType": "INTRADAY" if product_type == "INTRADAY" else "MARGIN",
            "orderType": "LIMIT",
            "validity": "DAY",
            "securityId": str(security_id),
            "quantity": quantity,
            "price": limit_price,
            "triggerPrice": 0.0
        }
        record = {
            "order_id": order_id,
            "broker": "DHANHQ",
            "symbol": symbol,
            "security_id": security_id,
            "status": "TRANSIT",
            "pending_price": limit_price,
            "fill_price": None,
            "quantity": quantity,
            "payload": dhan_payload,
            "placed_at": time.time()
        }
        self.order_book[order_id] = record
        return {"status": "SUCCESS", "order_id": order_id, "dhan_payload": dhan_payload}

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
        sl_order_id = f"DHAN_SL_{uuid.uuid4().hex[:8].upper()}"
        tgt_order_id = f"DHAN_TGT_{uuid.uuid4().hex[:8].upper()}"
        
        sl_leg = {
            "order_id": sl_order_id,
            "transactionType": "SELL",
            "orderType": "STOP_LOSS_MARKET",
            "securityId": str(security_id),
            "quantity": quantity,
            "triggerPrice": sl_val,
            "status": "PENDING_TRIGGER"
        }
        tgt_leg = {
            "order_id": tgt_order_id,
            "transactionType": "SELL",
            "orderType": "LIMIT",
            "securityId": str(security_id),
            "quantity": quantity,
            "price": tgt_val,
            "status": "PENDING_TRIGGER"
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
