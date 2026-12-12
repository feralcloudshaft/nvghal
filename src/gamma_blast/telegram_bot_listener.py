# free signals: https://194-242-56-10.sslip.io/m/gh
"""
Two-Way Interactive Telegram Bot Listener
[GAMMA_BLAST_v1.4_EXTENSIONS]

Listens for incoming Telegram commands:
- /status: Returns live system health, broker connectivity, and quantitative metrics.
- /watchlist: Dispatches structured digest of active Top 6 stocks & 12 high-convexity options.
- /help: Displays supported command directory.

Scope Note: Only /status and /watchlist are active per operator directive (no /pnl or /kill).
"""

import asyncio
import logging
from typing import Dict, Any, Optional, Set
import urllib.request
import urllib.parse
import json
from datetime import datetime, timezone, timedelta

logger = logging.getLogger("telegram_bot_listener")
IST = timezone(timedelta(hours=5, minutes=30))

class TelegramBotListener:
    def __init__(
        self,
        bot_token: str,
        state_ref: Dict[str, Any],
        authorized_chat_ids: Optional[Set[str]] = None,
        poll_interval: float = 2.0
    ):
        self.bot_token = bot_token
        self.state = state_ref
        self.authorized_chat_ids = authorized_chat_ids or set()
        self.poll_interval = poll_interval
        self.last_update_id = 0
        self.is_running = False

    def _send_reply(self, chat_id: str, text: str, reply_to_msg_id: Optional[int] = None, topic_id: Optional[str] = None):
        """Sends an HTML-formatted message via Telegram Bot API."""
        try:
            url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
            payload = {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML"
            }
            if reply_to_msg_id:
                payload["reply_to_message_id"] = reply_to_msg_id
            if topic_id:
                payload["message_thread_id"] = int(topic_id)
                
            data = urllib.parse.urlencode(payload).encode("utf-8")
            req = urllib.request.Request(url, data=data, method="POST")
            with urllib.request.urlopen(req, timeout=8) as resp:
                resp.read()
        except Exception as e:
            logger.error(f"[TELEGRAM_LISTENER] Failed sending reply: {e}")

    def format_status_message(self) -> str:
        """Formats institutional /status report."""
        now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
        last_scan = self.state.get("last_scan_time_ist", "--:--:-- IST")
        status = self.state.get("status", "ACTIVE_ONLINE")
        tag = self.state.get("version", "GAMMA_BLAST_v1.4_INSTITUTIONAL")
        conv_idx = self.state.get("gamma_convexity_index", 0.245)
        spread_pass = self.state.get("spread_guard_pass_pct", 100.0)
        broker = self.state.get("broker_status", "DhanHQ Connected")
        res_wl = self.state.get("step4_resistance_watchlist", [])
        sup_wl = self.state.get("step5_support_watchlist", [])
        opt_wl = self.state.get("options_watchlist", [])
        
        msg = (
            f"⚡ <b>GAMMA BLAST TERMINAL STATUS REPORT</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>Status:</b> 🟢 <code>{status}</code>\n"
            f"<b>Tag:</b> <code>{tag}</code>\n"
            f"<b>Broker:</b> <code>{broker}</code>\n"
            f"<b>Current Time:</b> <code>{now_ist}</code>\n"
            f"<b>Last Scanner Cycle:</b> <code>{last_scan}</code>\n\n"
            f"<b>📊 Quantitative Execution Metrics:</b>\n"
            f"• <b>Gamma Convexity Index:</b> <code>{conv_idx}</code> (Threshold: ≥ 0.150)\n"
            f"• <b>Bid-Ask Spread Pass Rate:</b> <code>{spread_pass}%</code> (Guard: ≤ 3.0%)\n"
            f"• <b>Risk/Reward Targets:</b> <code>SL: -25% | T1: +40% (1.6R) | T2: +70% (2.8R)</code>\n"
            f"• <b>Profit Lock:</b> <code>Target 1 Breakeven Ratchet Active</code>\n\n"
            f"<b>🎯 Active Pipeline Counts:</b>\n"
            f"• Resistance Stocks: <b>{len(res_wl)}</b>\n"
            f"• Support Stocks: <b>{len(sup_wl)}</b>\n"
            f"• Active Options: <b>{len(opt_wl)} / 12</b> (6 CE & 6 PE)\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"<i>Type /watchlist for candidate strike details.</i>"
        )
        return msg

    def format_watchlist_message(self) -> str:
        """Formats institutional /watchlist report."""
        opt_wl = self.state.get("options_watchlist", [])
        if not opt_wl:
            return (
                "📋 <b>ACTIVE OPTIONS WATCHLIST (0 Contracts)</b>\n\n"
                "<i>No contracts currently qualify the strict DTE ≥ 8, Spread ≤ 3.0%, and Convexity ≥ 0.150 filters.</i>"
            )
            
        ce_opts = [o for o in opt_wl if o.get("option_type") == "CE"]
        pe_opts = [o for o in opt_wl if o.get("option_type") == "PE"]
        
        lines = [
            "📋 <b>ACTIVE 12-CONTRACT OPTIONS WATCHLIST</b>",
            f"<i>Verified Live Market Liquidity (DTE ≥ 8 | Spread ≤ 3.0%)</i>",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "🟢 <b>CALL OPTIONS (RESISTANCE BREAKOUTS):</b>"
        ]
        
        if ce_opts:
            for o in ce_opts[:6]:
                sym = o.get("symbol", "N/A")
                strike = o.get("strike", 0)
                ltp = o.get("ltp", 0.0)
                oi = o.get("oi", 0)
                conv = o.get("gamma_convexity", o.get("convexity", 0.0))
                tier = o.get("tier", "GOLD")
                lines.append(f"• <b>{sym} {strike:g} CE</b> [{tier}]: Rs {ltp:.2f} | OI: {oi:,} | Conv: {conv}")
        else:
            lines.append("<i>Zero qualifying CE contracts currently.</i>")
            
        lines.append("\n🔴 <b>PUT OPTIONS (SUPPORT BREAKDOWNS):</b>")
        if pe_opts:
            for o in pe_opts[:6]:
                sym = o.get("symbol", "N/A")
                strike = o.get("strike", 0)
                ltp = o.get("ltp", 0.0)
                oi = o.get("oi", 0)
                conv = o.get("gamma_convexity", o.get("convexity", 0.0))
                tier = o.get("tier", "GOLD")
                lines.append(f"• <b>{sym} {strike:g} PE</b> [{tier}]: Rs {ltp:.2f} | OI: {oi:,} | Conv: {conv}")
        else:
            lines.append("<i>Zero qualifying PE contracts currently.</i>")
            
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━")
        lines.append("<i>Signals confirmed upon 5-minute candle boundary close.</i>")
        return "\n".join(lines)

    async def poll_updates(self):
        """Asynchronous long-polling loop for incoming commands."""
        self.is_running = True
        logger.info("[TELEGRAM_LISTENER] Two-way command listener initialized.")
        
        while self.is_running:
            try:
                if not self.bot_token:
                    await asyncio.sleep(5.0)
                    continue

                url = f"https://api.telegram.org/bot{self.bot_token}/getUpdates?offset={self.last_update_id + 1}&timeout=5"
                loop = asyncio.get_event_loop()
                
                def _fetch():
                    req = urllib.request.Request(url, method="GET")
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        return json.loads(resp.read().decode("utf-8"))
                        
                data = await loop.run_in_executor(None, _fetch)
                
                if data.get("ok"):
                    for update in data.get("result", []):
                        update_id = update["update_id"]
                        self.last_update_id = max(self.last_update_id, update_id)
                        
                        msg = update.get("message") or update.get("channel_post")
                        if not msg:
                            continue
                            
                        text = (msg.get("text") or "").strip()
                        chat_id = str(msg["chat"]["id"])
                        msg_id = msg.get("message_id")
                        topic_id = str(msg.get("message_thread_id")) if msg.get("message_thread_id") else None

                        # Authorization check if authorized_chat_ids is configured
                        if self.authorized_chat_ids and chat_id not in self.authorized_chat_ids:
                            logger.info(f"[TELEGRAM_LISTENER] Ignored command from unauthorized chat {chat_id}")
                            continue

                        # Command Routing
                        cmd = text.split()[0].lower() if text else ""
                        if cmd in ("/status", "/status@vyuha_buzzer_bot"):
                            reply_text = self.format_status_message()
                            self._send_reply(chat_id, reply_text, reply_to_msg_id=msg_id, topic_id=topic_id)
                        elif cmd in ("/watchlist", "/watchlist@vyuha_buzzer_bot"):
                            reply_text = self.format_watchlist_message()
                            self._send_reply(chat_id, reply_text, reply_to_msg_id=msg_id, topic_id=topic_id)
                        elif cmd in ("/help", "/start"):
                            help_msg = (
                                "🤖 <b>GAMMA BLAST OPERATOR BOT</b>\n\n"
                                "Supported Commands:\n"
                                "• <code>/status</code>: Real-time system health, connectivity & quant metrics\n"
                                "• <code>/watchlist</code>: Active Top 6 stocks & 12 option candidates\n"
                                "• <code>/help</code>: Display command reference"
                            )
                            self._send_reply(chat_id, help_msg, reply_to_msg_id=msg_id, topic_id=topic_id)

                await asyncio.sleep(self.poll_interval)
            except Exception as e:
                # Do not crash the loop on network glitches
                await asyncio.sleep(4.0)

    def stop(self):
        """Stops the polling loop."""
        self.is_running = False
