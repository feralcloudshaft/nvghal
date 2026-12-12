# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""
Telegram Alert Dispatcher
Strategy: Gamma_Blast_Options_strategy [v2.0 CLIENT_EDITION]

Formats and dispatches institutional trade setups and OTM options watchlist digests with:
- Contract, Expiry, Strike, and Option Type
- Entry, Stop Loss (-25%), Target 1 (+40% / +1.6R), Target 2 (+70% / +2.8R)
- Quick One-Tap Order Copy Block (STRICTLY WITHOUT BUY/SELL KEYWORDS)
- Dynamic Lot Sizer details and Greek Convexity
- Topic ID routing support for Telegram Supergroup Forum Topics
- Complete 12-Contract OTM Options Watchlist Radar Digest
"""

import os
import sys
import json
import urllib.request
import urllib.error
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timezone, timedelta
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))

def format_telegram_alert(payload: Dict[str, Any], include_targets: bool = True) -> str:
    """
    Builds clean, high-contrast institutional trade setup alert HTML.
    STRICT INVARIANT: Never outputs BUY or SELL keywords.
    """
    symbol = payload.get("symbol", "")
    contract = payload.get("contract", "")
    option_type = payload.get("option_type", "")
    strike = payload.get("strike", 0.0)
    expiry = payload.get("expiry", "")
    entry_price = float(payload.get("entry_price", payload.get("ltp", 0.0)))
    stop_loss = float(payload.get("stop_loss", entry_price * 0.75))
    target_1 = float(payload.get("target_1", entry_price * 1.40))
    target_2 = float(payload.get("target_2", entry_price * 1.70))
    chase_ceiling = float(payload.get("chase_ceiling", entry_price * 1.07))
    lot_size = int(payload.get("lot_size", 1))
    delta = float(payload.get("delta", 0.35))
    gamma = float(payload.get("gamma", 0.0025))
    dte = int(payload.get("dte", 8))
    spot = float(payload.get("spot_price", payload.get("cmp", 0.0)))
    vah = float(payload.get("vah", 0.0))
    val = float(payload.get("val", 0.0))
    avwap = float(payload.get("avwap", 0.0))
    expansion_score = float(payload.get("expansion_score", 0.0))
    time_str = payload.get("timestamp_ist", datetime.now(IST).strftime("%Y-%m-%d %I:%M:%S %p IST"))

    action_emoji = "🟢" if option_type == "CE" else "🔴"
    direction_label = "BULLISH BREAKOUT (CALL)" if option_type == "CE" else "BEARISH BREAKDOWN (PUT)"

    lines = [
        f"⚡ <b>[GAMMA_BLAST] TRADE SETUP ALERT</b> ⚡",
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        f"<blockquote>🎯 <b><a href=\"https://t.me/share/url?url={symbol}\">{symbol}</a></b>   •   <b><u>{int(strike) if strike else ''} {option_type}</u></b>   •   <code>{expiry}</code>  {action_emoji}",
        f"🧭 <b>Direction :</b> <b>{direction_label}</b>",
        f"⏰ <b>Timestamp :</b> <b>{time_str}</b></blockquote>",
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "",
        f"📊 <b>UNDERLYING PROFILE:</b>",
        f"• 🔹 <b>Symbol</b>          : <code>#{symbol}</code>",
    ]

    if spot > 0:
        lines.append(f"• 💵 <b>Spot CMP</b>        : <b>₹{spot:,.2f}</b>")
    if vah > 0 and val > 0:
        lines.append(f"• 🧱 <b>3-Day VAH / VAL</b>  : <b>₹{vah:,.2f}</b> / <b>₹{val:,.2f}</b>")
    if avwap > 0:
        lines.append(f"• 📈 <b>Monthly AVWAP</b>   : <b>₹{avwap:,.2f}</b>")
    if expansion_score != 0:
        lines.append(f"• 🚀 <b>Zone Proximity</b>  : <b>{expansion_score:+.2f}%</b> into Setup Pocket")

    lines.extend([
        "",
        f"⚡ <b><u>OPTION EXECUTION BOUNDS (GAMMA IGNITION)</u></b> ⚡",
        f"<blockquote>🎯 <b>TARGET STRIKE :</b> <b><u>   [ {int(strike) if strike else ''} {option_type} ]   </u></b>  {action_emoji}",
        f"   ↳ <i>Greeks: Delta {delta:.2f} • Gamma {gamma:.5f} • DTE: {dte}</i>",
        "",
        f"🟢 <b>ENTRY BAND       :</b> <b><u>₹{entry_price:.2f} – ₹{chase_ceiling:.2f}</u></b>",
        f"🛑 <b>Initial Stop Loss :</b> <b>₹{stop_loss:.2f} (-25.0% Structure SL • 1.0R Risk)</b>",
    ])

    if include_targets and target_1 > 0:
        lines.extend([
            f"🎯 <b>Target 1 (+40%)   :</b> <b>₹{target_1:.2f}</b> <i>(1:1.6R • Book 50% & Move SL to Breakeven)</i>",
            f"🏆 <b>Target 2 (+70%)   :</b> <b>₹{target_2:.2f}</b> <i>(1:2.8R • Runner Final Profit)</i>",
        ])

    exp_token = f"{expiry} " if expiry else ""
    order_line_1 = f"{symbol} {exp_token}{int(strike) if strike else ''} {option_type} @ {entry_price:.2f}"
    if target_2 > 0:
        order_line_2 = f"SL: {stop_loss:.2f} | T1: {target_1:.2f} (1.6R) | T2: {target_2:.2f} (2.8R)"
    else:
        order_line_2 = f"SL: {stop_loss:.2f} | T1: {target_1:.2f} (1.6R)"

    lines.extend([
        f"⚠️ <i>Strict Rule: DO NOT CHASE above ₹{chase_ceiling:.2f} (+7% max slippage)</i>",
        f"📦 <b>Contract Lot Size :</b> <b>{lot_size:,} shares</b></blockquote>",
        "",
        f"📋 <b>QUICK ONE-TAP ORDER COPY:</b>",
        f"<code>{order_line_1}\n{order_line_2}</code>",
        "",
        f"🛡️ <b>RISK GOVERNANCE:</b> Trade idea and entry parameters generated on volume-confirmed gamma ignition. Position sizing & capital allocation strictly per individual risk profile."
    ])

    return "\n".join(lines)

def format_watchlist_digest(watchlist_data: Dict[str, Any]) -> str:
    """
    Formats institutional digest of the 12 active OTM options (6 CE + 6 PE)
    and top watchlist stocks for on-demand broadcast to Telegram.
    """
    now_str = datetime.now(IST).strftime("%Y-%m-%d %I:%M:%S %p IST")
    options = watchlist_data.get("options", [])
    stocks_res = watchlist_data.get("resistance_stocks", [])
    stocks_sup = watchlist_data.get("support_stocks", [])

    ce_options = [o for o in options if o.get("option_type") == "CE" or str(o.get("contract", "")).endswith("CE")]
    pe_options = [o for o in options if o.get("option_type") == "PE" or str(o.get("contract", "")).endswith("PE")]

    lines = [
        f"⚡ <b>[GAMMA_BLAST] ACTIVE OTM OPTIONS RADAR DIGEST</b> ⚡",
        f"<i>Institutional Microstructure Watchlist • Real-Time Scan</i>",
        f"🕒 <b>Snapshot Time:</b> <code>{now_str}</code>",
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "",
        f"🟢 <b>TOP CALL OPTIONS (RESISTANCE BREAKOUT RADAR):</b>",
    ]

    if ce_options:
        for i, opt in enumerate(ce_options[:6], 1):
            contract = opt.get("contract", f"{opt.get('symbol')} {opt.get('strike')} CE")
            ltp = float(opt.get("ltp", opt.get("price", 0.0)))
            delta = float(opt.get("delta", 0.30))
            gamma = float(opt.get("gamma", 0.002))
            tier = opt.get("tier", "GOLD" if i <= 3 else "SILVER")
            tier_badge = "🥇" if tier == "GOLD" else "🥈"
            lines.append(f"  {tier_badge} <b>{contract}</b> | LTP: <b>₹{ltp:.2f}</b> | Δ: {delta:.2f} | Γ: {gamma:.4f}")
    else:
        lines.append("  <i>No Call options currently meeting strict OTM liquidity filters.</i>")

    lines.extend([
        "",
        f"🔴 <b>TOP PUT OPTIONS (SUPPORT BREAKDOWN RADAR):</b>",
    ])

    if pe_options:
        for i, opt in enumerate(pe_options[:6], 1):
            contract = opt.get("contract", f"{opt.get('symbol')} {opt.get('strike')} PE")
            ltp = float(opt.get("ltp", opt.get("price", 0.0)))
            delta = float(opt.get("delta", -0.30))
            gamma = float(opt.get("gamma", 0.002))
            tier = opt.get("tier", "GOLD" if i <= 3 else "SILVER")
            tier_badge = "🥇" if tier == "GOLD" else "🥈"
            lines.append(f"  {tier_badge} <b>{contract}</b> | LTP: <b>₹{ltp:.2f}</b> | Δ: {delta:.2f} | Γ: {gamma:.4f}")
    else:
        lines.append("  <i>No Put options currently meeting strict OTM liquidity filters.</i>")

    lines.extend([
        "",
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        f"🎯 <b>TOP UNDERLYING RADAR STOCKS:</b>",
    ])

    if stocks_res:
        res_symbols = [f"#{s.get('symbol')} ({s.get('dist_pct', 0.0):+.1f}%)" for s in stocks_res[:4]]
        lines.append(f"  • <b>Resistance CE Radar :</b> {', '.join(res_symbols)}")
    if stocks_sup:
        sup_symbols = [f"#{s.get('symbol')} ({s.get('dist_pct', 0.0):+.1f}%)" for s in stocks_sup[:4]]
        lines.append(f"  • <b>Support PE Radar    :</b> {', '.join(sup_symbols)}")

    lines.extend([
        "",
        f"🛡️ <i>Pre-Explosion Microstructure Engine • 25% SL Guard • 1:1.6 / 1:2.8 Target Bounds</i>"
    ])

    return "\n".join(lines)

def _dispatch_html_message(
    bot_token: str,
    chat_id: str,
    text_html: str,
    topic_id: Optional[str] = None
) -> Tuple[bool, str]:
    """Helper to dispatch HTML text payload to Telegram Bot API with Topic ID support."""
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload_dict: Dict[str, Any] = {
        "chat_id": chat_id,
        "text": text_html,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }

    if topic_id:
        try:
            tid = int(topic_id)
            if tid > 0:
                payload_dict["message_thread_id"] = tid
        except ValueError:
            pass

    data = json.dumps(payload_dict).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"}
    )

    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            res = json.loads(response.read().decode("utf-8"))
            if res.get("ok"):
                msg_id = res.get("result", {}).get("message_id")
                return True, f"Sent Message ID: {msg_id}"
            else:
                return False, f"Telegram error: {res.get('description')}"
    except urllib.error.HTTPError as e:
        body_err = e.read().decode("utf-8", errors="replace")
        try:
            d_err = json.loads(body_err)
            return False, f"Telegram API HTTP {e.code}: {d_err.get('description', body_err)}"
        except Exception:
            return False, f"Telegram API HTTP {e.code}: {body_err}"
    except Exception as e:
        return False, str(e)

def send_telegram_alert(
    bot_token: str,
    chat_id: str,
    payload: Dict[str, Any],
    topic_id: Optional[str] = None,
    include_targets: bool = True
) -> Tuple[bool, str]:
    """Sends formatted HTML alert to Telegram group/channel/topic."""
    if not bot_token or not chat_id:
        return False, "Missing bot_token or chat_id"

    text = format_telegram_alert(payload, include_targets=include_targets)
    return _dispatch_html_message(bot_token, chat_id, text, topic_id=topic_id)

def send_watchlist_digest(
    bot_token: str,
    chat_id: str,
    watchlist_data: Dict[str, Any],
    topic_id: Optional[str] = None
) -> Tuple[bool, str]:
    """Sends formatted OTM options watchlist digest to Telegram group/topic."""
    if not bot_token or not chat_id:
        return False, "Missing bot_token or chat_id"

    text = format_watchlist_digest(watchlist_data)
    return _dispatch_html_message(bot_token, chat_id, text, topic_id=topic_id)

class TelegramDispatcher:
    """
    Dispatcher class for Gamma_Blast_Options_strategy alerts.
    Loads credentials from config or environment, formats and dispatches messages.
    """
    def __init__(self, config: Optional[Dict[str, Any]] = None, bot_token: str = "", chat_id: str = "", topic_id: Optional[str] = None):
        cfg = config or {}
        self.bot_token = bot_token or os.environ.get("TELEGRAM_BOT_TOKEN", cfg.get("telegram", {}).get("bot_token", ""))
        self.chat_id = chat_id or os.environ.get("TELEGRAM_CHAT_ID", cfg.get("telegram", {}).get("chat_id", ""))
        self.topic_id = topic_id or os.environ.get("TELEGRAM_TOPIC_ID", cfg.get("telegram", {}).get("topic_id"))

    def dispatch_alert(self, payload: Dict[str, Any], include_targets: bool = True) -> Tuple[bool, str]:
        if not self.bot_token or not self.chat_id:
            return False, "Telegram credentials not configured in config/.env"
        return send_telegram_alert(
            bot_token=self.bot_token,
            chat_id=self.chat_id,
            payload=payload,
            topic_id=self.topic_id,
            include_targets=include_targets
        )

    def dispatch_trigger_alert(self, payload: Dict[str, Any], include_targets: bool = True) -> Tuple[bool, str]:
        """Convenience alias for unified automation runner."""
        return self.dispatch_alert(payload, include_targets=include_targets)

    def dispatch_watchlist(self, watchlist_data: Dict[str, Any]) -> Tuple[bool, str]:
        if not self.bot_token or not self.chat_id:
            return False, "Telegram credentials not configured in config/.env"
        return send_watchlist_digest(
            bot_token=self.bot_token,
            chat_id=self.chat_id,
            watchlist_data=watchlist_data,
            topic_id=self.topic_id
        )
