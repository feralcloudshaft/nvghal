# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""
Telegram Alert Dispatcher for Gamma Blast Options Strategy [GAMMA_BLAST_v1.4]
Institutional Multi-Session Alert Engine supporting:
1. Trade Setup Signal Alerts (Single-Option High-Conviction Triggers)
2. Complete OTM Options Watchlist Radar Digests (6 CE + 6 PE + Underlyings)
3. Direct routing to Supergroups with Topic Thread Support (e.g. Topic 8)
4. Clean Telegram <blockquote> styling matching institutional UI standards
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

def format_monthly_expiry(expiry_val: Any) -> str:
    """
    Parses and formats expiry date into standard Indian broker format: DD MMM (e.g. '29 SEP').
    Supports ISO (YYYY-MM-DD), standard Indian F&O (DD-MMM-YYYY), and compacted strings.
    """
    if not expiry_val:
        return ""
    val = str(expiry_val).strip()
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y", "%Y%m%d", "%d%b%Y", "%d%b%y"):
        try:
            dt = datetime.strptime(val, fmt)
            return dt.strftime("%d %b").upper()
        except ValueError:
            pass
    import re
    m_iso = re.search(r"(\d{4})-(\d{2})-(\d{2})", val)
    if m_iso:
        dt = datetime(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
        return dt.strftime("%d %b").upper()
    m_dmy = re.search(r"(\d{1,2})[- ]?([A-Za-z]{3})", val)
    if m_dmy:
        return f"{int(m_dmy.group(1)):02d} {m_dmy.group(2).upper()}"
    return val.upper()

def format_telegram_alert(payload: Dict[str, Any], include_targets: bool = False) -> str:
    """
    Builds clean, high-contrast institutional trade setup alert HTML.
    Adheres strictly to institutional Telegram layout with blockquote cards.
    """
    symbol = payload.get("symbol", "")
    contract = payload.get("contract", "")
    option_type = payload.get("option_type", "")
    strike = payload.get("strike", 0.0)
    expiry = payload.get("expiry", "")
    expiry_fmt = format_monthly_expiry(expiry)
    entry_price = float(payload.get("entry_price", 0.0))
    stop_loss = float(payload.get("stop_loss", entry_price * 0.75))
    target_1 = float(payload.get("target_1", entry_price * 1.40))
    target_2 = float(payload.get("target_2", entry_price * 1.70))
    chase_ceiling = float(payload.get("chase_ceiling", entry_price * 1.07))
    lot_size = int(payload.get("lot_size", 1))
    delta = float(payload.get("delta", 0.35))
    gamma = float(payload.get("gamma", 0.0025))
    dte = int(payload.get("dte", 8))
    spot = float(payload.get("spot_price", 0.0))
    vah = float(payload.get("vah", 0.0))
    val = float(payload.get("val", 0.0))
    avwap = float(payload.get("avwap", 0.0))
    expansion_score = float(payload.get("expansion_score", 0.0))
    time_str = payload.get("timestamp_ist", datetime.now(IST).strftime("%Y-%m-%d %I:%M:%S %p IST"))

    action_emoji = "🟢" if option_type == "CE" else "🔴"
    direction_label = "BULLISH BREAKOUT (CALL)" if option_type == "CE" else "BEARISH BREAKDOWN (PUT)"

    exp_header_token = expiry_fmt if expiry_fmt else (expiry if expiry else "MONTHLY")

    lines = [
        f"⚡ <b>[GAMMA_BLAST_v1] TRADE SETUP ALERT</b> ⚡",
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        f"<blockquote>🎯 <b><a href=\"https://t.me/share/url?url={symbol}\">{symbol}</a></b>   •   <b><u>{int(strike)} {option_type}</u></b>   •   <code>{exp_header_token}</code>  {action_emoji}",
        f"🧭 <b>Direction :</b> <b>{direction_label}</b>",
        f"⏰ <b>Timestamp :</b> <b>{time_str}</b></blockquote>",
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "",
        f"📊 <b>UNDERLYING PROFILE:</b>",
        f"• 🔹 <b>Symbol</b>          : 💎 <b><u><a href=\"https://t.me/share/url?url=%23{symbol}\">#{symbol}</a></u></b>",
    ]

    if spot > 0:
        lines.append(f"• 💵 <b>Spot CMP</b>        : <b>₹{spot:,.2f}</b>")
    if vah > 0 and val > 0:
        lines.append(f"• 🧱 <b>3-Day VAH / VAL</b>  : <b>₹{vah:,.2f}</b> / <b>₹{val:,.2f}</b>")
    if avwap > 0:
        lines.append(f"• 📈 <b>Monthly AVWAP</b>   : <b>₹{avwap:,.2f}</b>")
    if expansion_score != 0:
        lines.append(f"• 🚀 <b>Zone Proximity</b>  : <b>{expansion_score:+.2f}%</b> into Setup Pocket")

    target_strike_display = contract if contract else f"{int(strike)} {option_type}"

    lines.extend([
        "",
        f"⚡ <b><u>OPTION EXECUTION BOUNDS (GAMMA IGNITION)</u></b> ⚡",
        f"<blockquote>🎯 <b>TARGET STRIKE :</b> <b><u>   [ {target_strike_display} ]   </u></b>  {action_emoji}",
        f"   ↳ <i>Greeks: Delta {delta:.2f} • Gamma {gamma:.5f} • DTE: {dte}</i>",
        "",
        f"🟢 <b>ENTRY:</b> <b><u>₹{entry_price:.2f} – ₹{chase_ceiling:.2f}</u></b>",
        f"🛑 <b>STOP LOSS:</b> <b>₹{stop_loss:.2f} (-25.0% Structure SL)</b>",
    ])

    if include_targets and target_1 > 0:
        lines.extend([
            f"🎯 <b>Target 1 (+40%)   :</b> <b>₹{target_1:.2f}</b> <i>(Book 50% & Move SL to Breakeven)</i>",
            f"🏆 <b>Target 2 (+70%)   :</b> <b>₹{target_2:.2f}</b> <i>(Runner Final Profit)</i>",
        ])

    lines.extend([
        f"⚠️ <i>Strict Rule: DO NOT CHASE above ₹{chase_ceiling:.2f} (+7% max slippage)</i>",
        f"📦 <b>Contract Lot Size :</b> <b>{lot_size:,} shares</b></blockquote>",
        "",
        f"📋 <b>QUICK ORDER COPY:</b>",
    ])

    exp_token = f"{expiry_fmt} " if expiry_fmt else ""
    order_line_1 = f"{symbol} {exp_token}{int(strike)} {option_type} @ {entry_price:.2f}"
    if target_2 > 0:
        order_line_2 = f"SL: {stop_loss:.2f} | T1: {target_1:.2f} (1.6R) | T2: {target_2:.2f} (2.8R)"
    else:
        order_line_2 = f"SL: {stop_loss:.2f} | T1: {target_1:.2f} (1.6R)"

    lines.extend([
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
            sym = opt.get("symbol", "")
            contract = opt.get("contract", "")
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
            sym = opt.get("symbol", "")
            contract = opt.get("contract", "")
            ltp = float(opt.get("ltp", opt.get("price", 0.0)))
            delta = float(opt.get("delta", 0.30))
            gamma = float(opt.get("gamma", 0.002))
            tier = opt.get("tier", "GOLD" if i <= 3 else "SILVER")
            tier_badge = "🥇" if tier == "GOLD" else "🥈"
            lines.append(f"  {tier_badge} <b>{contract}</b> | LTP: <b>₹{ltp:.2f}</b> | Δ: {delta:.2f} | Γ: {gamma:.4f}")
    else:
        lines.append("  <i>No Put options currently meeting strict OTM liquidity filters.</i>")

    lines.extend([
        "",
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        f"🎯 <b>STOCKS IN TRIGGER POCKETS:</b>",
    ])

    if stocks_res:
        res_symbols = [f"#{s.get('symbol', s) if isinstance(s, dict) else s}" for s in stocks_res[:3]]
        lines.append(f"• <b>Approaching Resistance (Ceiling):</b> {', '.join(res_symbols)}")
    if stocks_sup:
        sup_symbols = [f"#{s.get('symbol', s) if isinstance(s, dict) else s}" for s in stocks_sup[:3]]
        lines.append(f"• <b>Approaching Support (Floor):</b> {', '.join(sup_symbols)}")

    lines.extend([
        "",
        f"📊 <b>EXECUTION GOVERNANCE:</b> All 12 contracts screened for DTE ≥ 2, Delta 0.20–0.45, and Bid-Ask Spread ≤ 3.0%. Awaiting Phase 3/4 Microstructure volume lift before entry trigger."
    ])

    return "\n".join(lines)

def send_telegram_alert(
    bot_token: str,
    chat_id: str,
    payload: Dict[str, Any],
    topic_id: Optional[str] = "8"
) -> Tuple[bool, str]:
    """Sends formatted HTML trade setup alert to Telegram group/topic."""
    if not bot_token or not chat_id:
        return False, "Missing bot_token or chat_id"

    text = format_telegram_alert(payload)
    return _dispatch_html_message(bot_token, chat_id, text, topic_id=topic_id)

def send_watchlist_digest(
    bot_token: str,
    chat_id: str,
    watchlist_data: Dict[str, Any],
    topic_id: Optional[str] = "8"
) -> Tuple[bool, str]:
    """Sends formatted OTM options watchlist digest to Telegram group/topic."""
    if not bot_token or not chat_id:
        return False, "Missing bot_token or chat_id"

    text = format_watchlist_digest(watchlist_data)
    return _dispatch_html_message(bot_token, chat_id, text, topic_id=topic_id)

def _dispatch_html_message(
    bot_token: str,
    chat_id: str,
    text: str,
    topic_id: Optional[str] = None
) -> Tuple[bool, str]:
    """Internal helper to dispatch message to Telegram API with error handling."""
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"

    body: Dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }

    if topic_id and str(topic_id).isdigit() and int(topic_id) > 0:
        body["message_thread_id"] = int(topic_id)

    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={"Content-Type": "application/json"})

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            res = json.loads(resp.read().decode())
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
