# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
import asyncio
import json
import time
import unittest
from pathlib import Path
import sys

# Ensure src is in python path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ktr_dashboard.ws_server import start_ws_thread, broadcast_trade
import websockets


class WebSocketServerIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Start ws server on port 8767
        start_ws_thread(host="127.0.0.1", port=8767)
        time.sleep(0.5)

    def test_websocket_broadcast_and_receive(self):
        async def client_test():
            uri = "ws://127.0.0.1:8767"
            async with websockets.connect(uri) as ws:
                # Wait briefly for client registration
                await asyncio.sleep(0.2)
                
                # Send a broadcast from backend
                payload = {
                    "id": 9999,
                    "symbol": "NIFTY26SEP24500CE",
                    "setup": "TEST_SETUP",
                    "price": 125.5
                }
                broadcast_trade(payload)
                
                # Receive with timeout
                msg = await asyncio.wait_for(ws.recv(), timeout=3.0)
                data = json.loads(msg)
                return data

        received_data = asyncio.run(client_test())
        self.assertEqual(received_data["id"], 9999)
        self.assertEqual(received_data["symbol"], "NIFTY26SEP24500CE")
        self.assertEqual(received_data["setup"], "TEST_SETUP")
        self.assertEqual(received_data["price"], 125.5)


if __name__ == "__main__":
    unittest.main()
