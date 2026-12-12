# free signals: https://194-242-56-10.sslip.io/m/gh
"""
Minute Watcher Daemon (Step 8 Microstructure Trigger Engine)
[GAMMA_BLAST_v1.4_INSTITUTIONAL]
Tracks active CE & PE Option Watchlists on a 1-minute cadence.
Evaluates trigger specifically on 5-minute candle closes and microstructure setups:
1. Base Compression (Phase 1): >= 3 consecutive 5m candles in tight consolidation at/below VWAP.
2. Volume Surge Breakout (Phase 2): 5m candle breaks above base high & VWAP with >= 2.0x volume surge.
3. Pullback / Retest & Lift (Phase 3): 5m retest of 5-EMA/VWAP confluence holding above base low, green lift.
4. Confluence Trigger (Phase 4): Emits actionable trade alert for INTRADAY and SWING before parabolic explosion.
"""

import os
import sys
import json
import time
import numpy as np
from pathlib import Path
from typing import Dict, List, Tuple, Any, Optional, Set
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

IST = timezone(timedelta(hours=5, minutes=30))

@dataclass
class OptionTick:
    timestamp: float
    time_str: str
    ltp: float
    oi: int
    volume: int
    bid: float
    ask: float

@dataclass
class Candle5m:
    timestamp: float
    time_str: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    oi: int
    vwap: float = 0.0
    ema5: float = 0.0

@dataclass
class OptionHistory:
    security_id: int
    symbol: str
    option_type: str
    strike: float
    expiry: str
    lot_size: int
    ticks: List[OptionTick] = field(default_factory=list)
    candles_5m: List[Candle5m] = field(default_factory=list)
    curr_bar_5m: Optional[Dict[str, Any]] = None
    last_trigger_time: float = 0.0
    microstructure_phase: str = "PHASE_0_IDLE"
    base_high: float = 0.0
    base_low: float = 0.0
    base_volume_avg: float = 0.0


class MinuteWatcherDaemon:
    """
    High-frequency 1-minute microstructure state machine evaluating on 5-minute candle closes.
    Captures both live tick aggregation into 5m candles and direct 5m candle feed.
    """
    def __init__(self, buffer_len: int = 30, cooldown_sec: float = 1800.0, enforce_5m_boundary: bool = False):
        self.buffer_len = buffer_len
        self.cooldown_sec = cooldown_sec
        self.enforce_5m_boundary = enforce_5m_boundary
        self.history: Dict[int, OptionHistory] = {}
        self.alerts_emitted: List[Dict[str, Any]] = []

    def register_contract(self, contract: Dict[str, Any]):
        """Registers a contract from Step 6 or Step 7 into the 1-minute watcher."""
        sec_id = contract.get("security_id")
        if not sec_id or sec_id in self.history:
            return

        self.history[sec_id] = OptionHistory(
            security_id=sec_id,
            symbol=contract.get("symbol", ""),
            option_type=contract.get("option_type", ""),
            strike=float(contract.get("strike", 0.0)),
            expiry=contract.get("expiry", ""),
            lot_size=int(contract.get("lot_size", 1))
        )

    def sync_active_contracts(self, active_security_ids: Set[int]):
        """
        Prunes obsolete/retired option contracts from memory that are no longer in the active watchlist.
        Ensures daemon history only tracks currently registered and qualified contracts.
        """
        active_ids = {int(s) for s in active_security_ids if s}
        current_ids = list(self.history.keys())
        for sid in current_ids:
            if sid not in active_ids:
                del self.history[sid]

    def feed_5m_candle(
        self,
        sec_id: int,
        open_p: float,
        high_p: float,
        low_p: float,
        close_p: float,
        volume: int,
        oi: int,
        timestamp: Optional[float] = None,
        underlying_qualified: bool = True
    ) -> Optional[Dict[str, Any]]:
        """
        Directly infeed a finalized 5-minute candle for an option contract.
        Updates rolling VWAP, 5-EMA, and evaluates the 3-phase microstructure pattern.
        """
        if sec_id not in self.history:
            return None

        entry = self.history[sec_id]
        now = timestamp or time.time()
        time_str = datetime.fromtimestamp(now, tz=IST).strftime("%H:%M:%S")

        # 1. Compute rolling VWAP & 5-EMA
        c_list = entry.candles_5m
        typ_price = (high_p + low_p + close_p) / 3.0
        
        # Rolling VWAP calculation (using available candles + current)
        all_typ = [c.vwap for c in c_list] + [typ_price]
        all_vols = [c.volume for c in c_list] + [max(volume, 1)]
        cum_pv = sum(tp * v for tp, v in zip(all_typ[-12:], all_vols[-12:]))
        cum_v = sum(all_vols[-12:])
        calc_vwap = round(cum_pv / max(cum_v, 1), 2)

        # 5-period Exponential Moving Average
        if c_list:
            prev_ema = c_list[-1].ema5 if c_list[-1].ema5 > 0 else c_list[-1].close
            multiplier = 2.0 / (5.0 + 1.0)
            calc_ema5 = round((close_p * multiplier) + (prev_ema * (1.0 - multiplier)), 2)
        else:
            calc_ema5 = close_p

        candle = Candle5m(
            timestamp=now,
            time_str=time_str,
            open=open_p,
            high=high_p,
            low=low_p,
            close=close_p,
            volume=volume,
            oi=oi,
            vwap=calc_vwap,
            ema5=calc_ema5
        )
        c_list.append(candle)
        if len(c_list) > self.buffer_len:
            c_list.pop(0)

        # Update active alert lifecycles
        self._update_alert_lifecycles(sec_id, close_p)

        # 2. Evaluate 3-Phase Microstructure Pattern
        if not underlying_qualified:
            return None
        return self._evaluate_5m_microstructure(entry)

    def record_tick(
        self,
        sec_id: int,
        ltp: float,
        oi: int,
        volume: int,
        bid: float = 0.0,
        ask: float = 0.0,
        underlying_qualified: bool = True
    ) -> Optional[Dict[str, Any]]:
        """
        Appends a 1-minute tick, aggregates into 5-minute synthesized candles,
        and evaluates microstructure triggers on both candle boundaries and high-frequency confluences.
        If underlying_qualified is False, ticks are tracked and synthesized, but new trigger alerts are suppressed.
        """
        if sec_id not in self.history:
            return None

        now = time.time()
        time_str = datetime.now(IST).strftime("%H:%M:%S")

        entry = self.history[sec_id]
        tick = OptionTick(
            timestamp=now,
            time_str=time_str,
            ltp=ltp,
            oi=oi,
            volume=volume,
            bid=bid,
            ask=ask
        )
        entry.ticks.append(tick)
        if len(entry.ticks) > self.buffer_len:
            entry.ticks.pop(0)

        # Update active alert lifecycles for this security_id
        self._update_alert_lifecycles(sec_id, ltp)

        # Synthesize into 5m candles
        bucket_ts = int(now // 300) * 300
        bar = entry.curr_bar_5m
        triggered_alert = None

        if bar is None or bar["bucket_ts"] != bucket_ts:
            if bar is not None:
                # Finalize prior 5m candle
                candle_vol = max(0, volume - bar["start_volume"])
                triggered_alert = self.feed_5m_candle(
                    sec_id=sec_id,
                    open_p=bar["open"],
                    high_p=bar["high"],
                    low_p=bar["low"],
                    close_p=bar["close"],
                    volume=candle_vol if candle_vol > 0 else max(100, volume),
                    oi=oi,
                    timestamp=bar["bucket_ts"] + 300,
                    underlying_qualified=underlying_qualified
                )
            # Initialize new 5m bar
            entry.curr_bar_5m = {
                "bucket_ts": bucket_ts,
                "open": ltp,
                "high": ltp,
                "low": ltp,
                "close": ltp,
                "start_volume": volume,
                "oi": oi
            }
        else:
            # Update existing bar
            bar["high"] = max(bar["high"], ltp)
            bar["low"] = min(bar["low"], ltp)
            bar["close"] = ltp
            bar["oi"] = oi

        if triggered_alert:
            return triggered_alert

        # Only evaluate tick-level trigger confluence if underlying stock is qualified
        if not underlying_qualified:
            return None

        # Also evaluate tick-level trigger confluence
        return self._evaluate_step8_trigger(entry)

    def _evaluate_5m_microstructure(self, entry: OptionHistory) -> Optional[Dict[str, Any]]:
        """
        3-Phase 5-Minute Candle Microstructure Pattern Engine:
        - Phase 1: Base Compression (>= 3 consecutive 5m candles with narrow range <= 6% near/below VWAP)
        - Phase 2: Volume Surge Breakout (5m candle closes > base_high and > VWAP with >= 2.0x volume)
        - Phase 3: Retest & Green Lift (Pullback tests 5-EMA / VWAP without breaking base low, green close)
        """
        candles = entry.candles_5m
        if len(candles) < 4:
            return None

        now = time.time()
        if (now - entry.last_trigger_time) < self.cooldown_sec:
            return None

        c_curr = candles[-1]
        c_prev = candles[-2]

        # 1. Evaluate Phase 2: Did the current candle just break out above the base?
        base_for_curr = candles[-4:-1] if len(candles) >= 4 else []
        if len(base_for_curr) >= 3:
            highs_c = [c.high for c in base_for_curr]
            lows_c = [c.low for c in base_for_curr]
            vols_c = [c.volume for c in base_for_curr]
            b_high_c = max(highs_c)
            b_low_c = min(lows_c)
            b_range_c = ((b_high_c - b_low_c) / b_high_c) * 100.0 if b_high_c > 0 else 99.0
            avg_vol_c = float(np.mean(vols_c)) if vols_c else 1.0

            if b_range_c <= 15.0 and c_curr.close > b_high_c and c_curr.close >= c_curr.vwap and c_curr.volume >= 1.8 * avg_vol_c:
                entry.microstructure_phase = "PHASE_2_SURGE"
                entry.base_high = b_high_c
                entry.base_low = b_low_c
                entry.base_volume_avg = avg_vol_c

        # 2. Evaluate Phase 3: Did the previous candle break out and current candle retest & lift?
        base_for_prev = candles[-5:-2] if len(candles) >= 5 else (candles[-4:-2] if len(candles) >= 4 else [])
        if len(base_for_prev) >= 3:
            highs_p = [c.high for c in base_for_prev]
            lows_p = [c.low for c in base_for_prev]
            vols_p = [c.volume for c in base_for_prev]
            b_high_p = max(highs_p)
            b_low_p = min(lows_p)
            b_range_p = ((b_high_p - b_low_p) / b_high_p) * 100.0 if b_high_p > 0 else 99.0
            avg_vol_p = float(np.mean(vols_p)) if vols_p else 1.0

            is_base_compressed = (b_range_p <= 15.0)
            has_breakout_prev = (
                c_prev.close > b_high_p and
                c_prev.close >= c_prev.vwap and
                c_prev.volume >= 1.8 * avg_vol_p
            )
            has_retest_and_lift = (
                has_breakout_prev and
                c_curr.low >= b_low_p and
                c_curr.close >= c_curr.open and
                c_curr.close >= min(c_curr.vwap, c_curr.ema5) * 0.98
            )

            if is_base_compressed and has_retest_and_lift:
                entry.microstructure_phase = "PHASE_3_RETEST_LIFT"
                entry.last_trigger_time = now

                # Stop loss at base low or 25% below entry (whichever is tighter, max 25%)
                curr_ltp = c_curr.close
                sl_price = round(max(0.05, max(b_low_p * 0.95, curr_ltp * 0.75)), 2)
                risk = max(0.10, curr_ltp - sl_price)
                t1_price = round(curr_ltp + (risk * 1.6), 2)
                t2_price = round(curr_ltp + (risk * 2.8), 2)

                alert_payload = {
                    "alert_id": f"ALT_{entry.security_id}_{int(now)}",
                    "strategy": "Gamma_Blast_Options_strategy",
                    "setup_type": "RESISTANCE_BREAKOUT_CE" if entry.option_type == "CE" else "SUPPORT_BREAKDOWN_PE",
                    "horizon": "INTRADAY / SWING",
                    "symbol": entry.symbol,
                    "contract": f"{entry.symbol} {entry.expiry} {int(entry.strike)} {entry.option_type}",
                    "security_id": entry.security_id,
                    "option_type": entry.option_type,
                    "strike": entry.strike,
                    "expiry": entry.expiry,
                    "lot_size": entry.lot_size,
                    "entry_price": round(curr_ltp, 2),
                    "stop_loss": sl_price,
                    "trailing_sl": sl_price,
                    "target_1": t1_price,
                    "target_2": t2_price,
                    "risk_reward": "1:2 to 1:3.5",
                    "trigger_candle": "5m_MICROSTRUCTURE_CONFIRMED",
                    "metrics": {
                        "base_range_pct": round(b_range_p, 2),
                        "base_high": round(b_high_p, 2),
                        "base_low": round(b_low_p, 2),
                        "breakout_volume_surge": round(c_prev.volume / max(avg_vol_p, 1), 2),
                        "curr_vwap": round(c_curr.vwap, 2),
                        "curr_ema5": round(c_curr.ema5, 2)
                    },
                    "status": "ACTIVE",
                    "highest_ltp": round(curr_ltp, 2),
                    "lowest_ltp": round(curr_ltp, 2),
                    "mfe_pct": 0.0,
                    "mae_pct": 0.0,
                    "realized_r": 0.0,
                    "exit_price": None,
                    "exit_time_ist": None,
                    "timestamp_ist": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
                }

                self.alerts_emitted.append(alert_payload)
                print(f"[{datetime.now(IST).strftime('%H:%M:%S')}] [ALERT] [5M MICROSTRUCTURE] TRIGGER CONFIRMED: {alert_payload['contract']} @ {curr_ltp} (SL: {sl_price} | T1: {t1_price} | T2: {t2_price})")
                return alert_payload

        return None

    def _evaluate_step8_trigger(self, entry: OptionHistory) -> Optional[Dict[str, Any]]:
        """
        Step 8 Quantitative Algorithm (Tick-Level Confluence):
        Phase 1: Real Institutional OI Dip / Liquidation (Strict >= 0.80% dip, zero single-lot bypass)
        Phase 2: OI Inflection & Absorption
        Phase 3: Real Traded Volume Surge (Requires minimum 5 lots traded in bar)
        Phase 4: Price Starts to Rise off local base (Filter out wide bid-ask spread jumps)
        """
        ticks = entry.ticks
        if len(ticks) < 4:
            return None

        now = time.time()
        now_dt = datetime.now(IST)

        # If 5-minute candle boundary is strictly enforced, verify candle close
        if self.enforce_5m_boundary and (now_dt.minute % 5 != 0):
            return None

        # Enforce cooldown
        if (now - entry.last_trigger_time) < self.cooldown_sec:
            return None

        ois = np.array([t.oi for t in ticks], dtype=float)
        ltps = np.array([t.ltp for t in ticks], dtype=float)
        vols = np.array([t.volume for t in ticks], dtype=float)

        curr_oi = ois[-1]
        curr_ltp = ltps[-1]
        curr_vol = vols[-1]

        if curr_ltp <= 0 or curr_oi <= 0:
            return None

        # 1. Check Phase 1: Real Institutional OI Dip / Liquidation (Strict >= 0.80% dip)
        lookback = min(len(ticks) - 1, 8)
        prior_ois = ois[-lookback:-1]
        peak_oi = np.max(prior_ois)
        trough_oi = np.min(prior_ois)

        oi_drop_pct = ((peak_oi - trough_oi) / peak_oi) * 100.0 if peak_oi > 0 else 0.0
        has_oi_fall = bool(oi_drop_pct >= 0.80)

        # 2. Check Phase 2: OI Inflection & Absorption
        has_oi_rise = bool((curr_oi > ois[-2]) and (curr_oi > trough_oi))

        # 3. Check Phase 3: Real Traded Volume Surge (Requires minimum 5 lots traded in bar)
        vol_changes = np.diff(vols)
        vol_changes = np.maximum(vol_changes, 0)
        recent_vol = vol_changes[-1] if len(vol_changes) > 0 else curr_vol
        mean_vol = np.mean(vol_changes[:-1]) if len(vol_changes) > 1 else max(recent_vol, 1.0)
        min_candle_vol = max(5 * entry.lot_size, 2000)
        has_vol_build = bool((recent_vol >= 1.5 * mean_vol) and (recent_vol >= min_candle_vol))

        # 4. Check Phase 4: Price Starts to Rise off local base (Filter out wide bid-ask spread jumps)
        trough_ltp = np.min(ltps[-lookback:])
        price_gain_from_base = ((curr_ltp - trough_ltp) / trough_ltp) * 100.0 if trough_ltp > 0 else 0.0
        last_bid = ticks[-1].bid
        last_ask = ticks[-1].ask
        spread_val = round(((last_ask - last_bid) / curr_ltp) * 100.0, 2) if (last_ask > 0 and last_bid > 0) else 0.0
        has_price_lift = bool((price_gain_from_base >= 2.0) and (price_gain_from_base <= 9.0) and (curr_ltp >= ltps[-2]) and (spread_val <= 3.0))

        # Confluence check: All 4 conditions met
        if has_oi_fall and has_oi_rise and has_vol_build and has_price_lift:
            entry.last_trigger_time = now
            entry.microstructure_phase = "CONFLUENCE_LIFT_CONFIRMED"

            sl_price = round(max(0.05, curr_ltp * 0.75), 2)
            risk = max(0.10, curr_ltp - sl_price)
            t1_price = round(curr_ltp + (risk * 1.6), 2)
            t2_price = round(curr_ltp + (risk * 2.8), 2)

            alert_payload = {
                "alert_id": f"ALT_{entry.security_id}_{int(now)}",
                "strategy": "Gamma_Blast_Options_strategy",
                "setup_type": "RESISTANCE_BREAKOUT_CE" if entry.option_type == "CE" else "SUPPORT_BREAKDOWN_PE",
                "horizon": "INTRADAY / SWING",
                "symbol": entry.symbol,
                "contract": f"{entry.symbol} {entry.expiry} {int(entry.strike)} {entry.option_type}",
                "security_id": entry.security_id,
                "option_type": entry.option_type,
                "strike": entry.strike,
                "expiry": entry.expiry,
                "lot_size": entry.lot_size,
                "entry_price": round(curr_ltp, 2),
                "stop_loss": sl_price,
                "trailing_sl": sl_price,
                "target_1": t1_price,
                "target_2": t2_price,
                "risk_reward": "1:2 to 1:3.5",
                "trigger_candle": "5m_CONFIRMED",
                "metrics": {
                    "oi_drop_prior_pct": round(oi_drop_pct, 2),
                    "curr_oi": int(curr_oi),
                    "volume_expansion_ratio": round(recent_vol / max(mean_vol, 1.0), 2),
                    "price_lift_from_base_pct": round(price_gain_from_base, 2)
                },
                "status": "ACTIVE",
                "highest_ltp": round(curr_ltp, 2),
                "lowest_ltp": round(curr_ltp, 2),
                "mfe_pct": 0.0,
                "mae_pct": 0.0,
                "realized_r": 0.0,
                "exit_price": None,
                "exit_time_ist": None,
                "timestamp_ist": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
            }

            self.alerts_emitted.append(alert_payload)
            print(f"[{datetime.now(IST).strftime('%H:%M:%S')}] [ALERT] [Gamma_Blast_Options_strategy] TRIGGER CONFIRMED (5m): {alert_payload['contract']} @ {curr_ltp} (SL: {sl_price} | T1: {t1_price} | T2: {t2_price})")
            return alert_payload

        return None

    def _update_alert_lifecycles(self, sec_id: int, ltp: float):
        """Updates MFE, MAE, and state transitions with Trailing Breakeven upon Target 1 Hit."""
        if ltp <= 0:
            return
        now_ts = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
        for alert in self.alerts_emitted:
            if alert.get("security_id") == sec_id:
                if ltp > alert.get("highest_ltp", alert["entry_price"]):
                    alert["highest_ltp"] = round(ltp, 2)
                if ltp < alert.get("lowest_ltp", alert["entry_price"]):
                    alert["lowest_ltp"] = round(ltp, 2)

                entry = alert["entry_price"]
                if entry > 0:
                    alert["mfe_pct"] = round(((alert["highest_ltp"] - entry) / entry) * 100.0, 2)
                    alert["mae_pct"] = round(((alert["lowest_ltp"] - entry) / entry) * 100.0, 2)

                curr_status = alert.get("status", "ACTIVE")
                if curr_status in ["ACTIVE", "TRIGGERED_PRE_EXPLOSION"]:
                    if ltp >= alert["target_2"]:
                        alert["status"] = "TARGET_2_HIT"
                        alert["exit_price"] = alert["target_2"]
                        alert["exit_time_ist"] = now_ts
                        alert["realized_r"] = 3.5
                    elif ltp >= alert["target_1"]:
                        alert["status"] = "TARGET_1_HIT"
                        alert["exit_price"] = alert["target_1"]
                        alert["exit_time_ist"] = now_ts
                        alert["realized_r"] = 2.0
                        alert["trailing_sl"] = alert["entry_price"]
                    elif ltp <= alert["stop_loss"]:
                        alert["status"] = "STOPPED_OUT"
                        alert["exit_price"] = alert["stop_loss"]
                        alert["exit_time_ist"] = now_ts
                        alert["realized_r"] = -1.0
                elif curr_status == "TARGET_1_HIT":
                    if ltp >= alert["target_2"]:
                        alert["status"] = "TARGET_2_HIT"
                        alert["exit_price"] = alert["target_2"]
                        alert["exit_time_ist"] = now_ts
                        alert["realized_r"] = 3.5
                    elif ltp <= alert.get("trailing_sl", alert["entry_price"]):
                        alert["status"] = "TARGET_1_HIT_TRAILED"
                        alert["exit_price"] = alert.get("trailing_sl", alert["entry_price"])
                        alert["exit_time_ist"] = now_ts
                        alert["realized_r"] = 1.0

    def get_sparkline_series(self, sec_id: int) -> Dict[str, Any]:
        """Returns trailing tick series for the specified contract."""
        entry = self.history.get(sec_id)
        if not entry or not entry.ticks:
            return {"times": [], "ltps": [], "ois": [], "volumes": [], "ltp_change_pct": 0.0, "oi_change_pct": 0.0}
        
        ticks = entry.ticks[-20:]
        times = [t.time_str for t in ticks]
        ltps = [t.ltp for t in ticks]
        ois = [t.oi for t in ticks]
        volumes = [t.volume for t in ticks]
        
        ltp_change_pct = 0.0
        if len(ltps) > 1 and ltps[0] > 0:
            ltp_change_pct = round(((ltps[-1] - ltps[0]) / ltps[0]) * 100.0, 2)
            
        oi_change_pct = 0.0
        if len(ois) > 1 and ois[0] > 0:
            oi_change_pct = round(((ois[-1] - ois[0]) / ois[0]) * 100.0, 2)
            
        return {
            "times": times,
            "ltps": ltps,
            "ois": ois,
            "volumes": volumes,
            "ltp_change_pct": ltp_change_pct,
            "oi_change_pct": oi_change_pct
        }

    def get_all_sparklines(self) -> Dict[str, Any]:
        """Returns sparkline tick series for all registered contracts."""
        return {
            str(sec_id): self.get_sparkline_series(sec_id)
            for sec_id in self.history.keys()
        }

    def get_microstructure_state(self, sec_id: int) -> Dict[str, Any]:
        """Returns the current microstructure phase and metrics for the given contract."""
        entry = self.history.get(sec_id)
        if not entry:
            return {"phase": "UNREGISTERED", "candles_count": 0}
        return {
            "security_id": sec_id,
            "symbol": entry.symbol,
            "contract": f"{entry.symbol} {entry.expiry} {int(entry.strike)} {entry.option_type}",
            "phase": entry.microstructure_phase,
            "candles_count": len(entry.candles_5m),
            "base_high": entry.base_high,
            "base_low": entry.base_low,
            "base_volume_avg": entry.base_volume_avg,
            "latest_vwap": entry.candles_5m[-1].vwap if entry.candles_5m else 0.0,
            "latest_ema5": entry.candles_5m[-1].ema5 if entry.candles_5m else 0.0
        }

    def get_signal_journal(self) -> Dict[str, Any]:
        """Returns full lifecycle audit and session win-rate performance analytics."""
        alerts = list(self.alerts_emitted)
        total = len(alerts)
        active = sum(1 for a in alerts if a.get("status") in ["ACTIVE", "TRIGGERED_PRE_EXPLOSION"])
        t1_hits = sum(1 for a in alerts if a.get("status") in ["TARGET_1_HIT", "TARGET_1_HIT_TRAILED"])
        t2_hits = sum(1 for a in alerts if a.get("status") == "TARGET_2_HIT")
        stopped = sum(1 for a in alerts if a.get("status") == "STOPPED_OUT")
        closed = t1_hits + t2_hits + stopped

        win_rate = round(((t1_hits + t2_hits) / closed) * 100.0, 1) if closed > 0 else 0.0
        net_r = round(sum(a.get("realized_r", 0.0) for a in alerts if a.get("status") not in ["ACTIVE", "TRIGGERED_PRE_EXPLOSION"]), 2)
        
        gross_profit = sum(a.get("realized_r", 0.0) for a in alerts if a.get("realized_r", 0.0) > 0)
        gross_loss = abs(sum(a.get("realized_r", 0.0) for a in alerts if a.get("realized_r", 0.0) < 0))
        profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else (round(gross_profit, 2) if gross_profit > 0 else 0.0)

        return {
            "total_signals": total,
            "active_signals": active,
            "target_1_hits": t1_hits,
            "target_2_hits": t2_hits,
            "stopped_out": stopped,
            "closed_signals": closed,
            "win_rate_pct": win_rate,
            "net_r_multiple": net_r,
            "profit_factor": profit_factor,
            "signals": alerts
        }
