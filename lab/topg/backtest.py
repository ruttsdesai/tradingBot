"""
Stage 2 backtest of the TOPG bot rules (docs/TOPG_BOT_SPEC.md, pre-registered
26 Dec 2026). Every numbered rule below is the spec's mechanics, in order.

Input: XAUUSD 1-minute BID candles (UTC index), plus real ASK candles when available
(OANDA); otherwise ask = bid + $0.35. Structure is computed on bid, as TradingView shows.

  1. Levels   - structure engine on 15m and 1H bars built from the 1m data; A+ only;
                a level is usable from the CLOSE of the bar that made it until the
                close of the bar that ended it (tap, deletion, trim, promotion).
  2. Arm      - the first 1m bar touching a usable level. If that first touch is
                outside a trading window, the level is spent (TradingView would
                deactivate it on that touch) and is not traded.
  3. Expire   - 1m close beyond the zone's far edge, 120 min after arming, or the
                trading window closing.
  4. Trigger  - a 1m CHOCH (same engine on 1m bars) in the level's direction while
                armed; entry at the NEXT 1m open.
  5. Stop     - zone far edge -/+ 6 pips ($0.60). Wider than 25 pips ($2.50):
                skip the trigger, stay armed.
  6. Target   - nearest opposing A+ level on the same timeframe, capped at 100 pips
                (15m) / 200 pips (1H). Closer than +1R: skip the trigger, stay armed
                (clarified 26 Dec 2026, before any results; see the spec).
  7. Manage   - half off at +1R, stop unchanged, rest to target / stop / 16:30 NY.
                Stop checked before targets inside a bar; gaps fill at the open.
  8. News     - no entries 08:15-08:45 New York.
  9. Risk     - 0.5% of equity per trade, max 2 open, no entries after 2 losses a day.
 10. Costs    - real bid/ask (or $0.35 spread), +$0.10 slippage on stop exits; --stress
                widens the spread to twice its size and doubles slippage.

Gold pips here follow the course's MT5 convention: 1 pip = $0.10.
"""

from __future__ import annotations

import argparse
import math
import os
import statistics as st
import sys
from dataclasses import dataclass

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from structure import StructureEngine  # noqa: E402

PIP = 0.10
STOP_PAD = 6 * PIP
MAX_STOP = 25 * PIP
CAP = {"15min": 100 * PIP, "60min": 200 * PIP}
ARM_MINUTES = 120
RISK = 0.005
MAX_OPEN = 2
MAX_DAILY_LOSSES = 2


@dataclass
class Setup:
    tf: str
    side: int
    top: float
    bot: float
    label: str
    avail_from: pd.Timestamp
    avail_to: pd.Timestamp | None
    armed_at: int | None = None
    done: bool = False


@dataclass
class Trade:
    tf: str
    label: str
    side: int
    entry_i: int
    entry: float
    stop: float
    target: float
    risk_r: float            # price distance entry->stop
    units: float
    risk_usd: float
    half_done: bool = False
    pnl: float = 0.0
    exit_i: int | None = None
    exit_reason: str = ""
    session: str = ""

    @property
    def r(self) -> float:
        return self.pnl / self.risk_usd


def resample(m1: pd.DataFrame, rule: str) -> pd.DataFrame:
    return m1.resample(rule).agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def engine_on(df: pd.DataFrame, tf: str) -> StructureEngine:
    return StructureEngine(df["open"].to_numpy(float), df["high"].to_numpy(float),
                           df["low"].to_numpy(float), df["close"].to_numpy(float), tf).run()


def build_setups(m1: pd.DataFrame) -> list[Setup]:
    out = []
    for tf in ("15min", "60min"):
        bars = resample(m1, tf)
        step = pd.Timedelta(tf)
        eng = engine_on(bars, tf)
        idx = bars.index
        for lv in eng.all_levels:
            if not lv.aplus:
                continue
            for start, end in lv.windows:
                out.append(Setup(tf, lv.side, lv.top, lv.bot, lv.txt,
                                 idx[start] + step,
                                 (idx[end] + step) if end is not None else None))
    return out


def session_masks(index: pd.DatetimeIndex):
    utc = index.tz_localize("UTC")
    lon = utc.tz_convert("Europe/London")
    ny = utc.tz_convert("America/New_York")
    lon_m = lon.hour * 60 + lon.minute
    ny_m = ny.hour * 60 + ny.minute
    in_lon = (lon_m >= 7 * 60) & (lon_m < 11 * 60)
    in_ny = (ny_m >= 8 * 60) & (ny_m < 11 * 60 + 30)
    news = (ny_m >= 8 * 60 + 15) & (ny_m < 8 * 60 + 45)
    flat = ny_m >= 16 * 60 + 30
    ny_day = np.array(ny.date)
    sess = np.where(in_lon, "London", np.where(in_ny, "New York", ""))
    return np.asarray(in_lon | in_ny), np.asarray(news), np.asarray(flat), ny_day, sess


def atr_1m(h, l, c, n=14):
    """Wilder ATR of 1-minute candles (as ta.atr)."""
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    out = np.empty_like(tr)
    out[:n] = np.nan
    out[n - 1] = tr[:n].mean()
    for k in range(n, len(tr)):
        out[k] = out[k - 1] + (tr[k] - out[k - 1]) / n
    return out


def run(m1: pd.DataFrame, spread: float = 0.35, slip: float = 0.10, equity0: float = 10_000.0,
        ask: pd.DataFrame | None = None, spread_mult: float = 1.0, version: int = 1):
    """version 1 = rules as pre-registered first; version 2 = the two pre-registered
    changes (stop beyond the 1-minute swing; course pips scaled by f = max(1, ATR/$1))."""
    """m1 = BID candles. `ask` = matching ASK candles (real spread); without it, ask =
    bid + `spread`. spread_mult=2 widens whichever spread is used to twice its size."""
    o, h, l, c = (m1[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    if ask is not None:
        ao, ah, al = (ask[k].to_numpy(float) for k in ("open", "high", "low"))
        ao, ah, al = o + (ao - o) * spread_mult, h + (ah - h) * spread_mult, l + (al - l) * spread_mult
    else:
        ao, ah, al = o + spread * spread_mult, h + spread * spread_mult, l + spread * spread_mult
    t = m1.index
    window, news, flat, ny_day, sess = session_masks(t)
    atr = atr_1m(h, l, c) if version == 2 else None
    choch = {}
    for ev in engine_on(m1, "1min").events:
        if ev.kind == "CHOCH":
            choch[ev.bar] = ev.side

    setups = build_setups(m1)
    setups.sort(key=lambda s: s.avail_from)
    by_tf = {"15min": [s for s in setups if s.tf == "15min"], "60min": [s for s in setups if s.tf == "60min"]}

    # Rule 2, vectorised: each setup's FIRST touch while usable, found by array
    # search (chunked so long-untouched zones stay cheap). Same result as checking
    # every waiting zone on every bar, at a fraction of the cost.
    tv = t.values
    touches: dict[int, list[Setup]] = {}
    CH = 20_000
    for s_ in setups:
        a0 = int(np.searchsorted(tv, np.datetime64(s_.avail_from), "left"))
        a1 = int(np.searchsorted(tv, np.datetime64(s_.avail_to), "left")) if s_.avail_to is not None else len(t)
        k = a0
        while k < a1:
            e = min(k + CH, a1)
            hit = (h[k:e] >= s_.bot) & (l[k:e] <= s_.top)
            if hit.any():
                touches.setdefault(k + int(hit.argmax()), []).append(s_)
                break
            k = e
    armed: list[Setup] = []
    open_trades: list[Trade] = []
    trades: list[Trade] = []
    equity = equity0
    curve = []
    losses_today, today = 0, None
    from collections import Counter
    funnel = Counter(zones=len(setups))

    def usable(s: Setup, ts) -> bool:
        return s.avail_from <= ts and (s.avail_to is None or ts < s.avail_to)

    def opposing_target(tf, side, entry, ts, f=1.0):
        best = None
        for s in by_tf[tf]:
            if s.side == -side and usable(s, ts) and not s.done:
                edge = s.bot if side == 1 else s.top
                if (side == 1 and edge > entry) or (side == -1 and edge < entry):
                    d = abs(edge - entry)
                    best = d if best is None or d < best else best
        cap = CAP[tf] * f
        return entry + side * (min(best, cap) if best is not None else cap)

    for i in range(len(t)):
        ts = t[i]
        if ny_day[i] != today:
            today, losses_today = ny_day[i], 0

        # --- manage open trades on this bar (rule 7)
        for tr in list(open_trades):
            if tr.side == 1:            # a long exits at the bid
                ex_o, ex_h, ex_l = o[i], h[i], l[i]
            else:                       # a short exits at the ask
                ex_o, ex_h, ex_l = ao[i], ah[i], al[i]
            remaining = 0.5 if tr.half_done else 1.0
            if flat[i] and i > tr.entry_i:
                tr.pnl += tr.side * (ex_o - tr.entry) * tr.units * remaining
                tr.exit_i, tr.exit_reason = i, "16:30 flat"
            elif (tr.side == 1 and ex_l <= tr.stop) or (tr.side == -1 and ex_h >= tr.stop):
                fill = (min(ex_o, tr.stop) - slip) if tr.side == 1 else (max(ex_o, tr.stop) + slip)
                tr.pnl += tr.side * (fill - tr.entry) * tr.units * remaining
                tr.exit_i, tr.exit_reason = i, "stop" if not tr.half_done else "stop after +1R"
            else:
                one_r = tr.entry + tr.side * tr.risk_r
                if not tr.half_done and ((tr.side == 1 and ex_h >= one_r) or (tr.side == -1 and ex_l <= one_r)):
                    fill = max(ex_o, one_r) if tr.side == 1 else min(ex_o, one_r)
                    tr.pnl += tr.side * (fill - tr.entry) * tr.units * 0.5
                    tr.half_done = True
                if (tr.side == 1 and ex_h >= tr.target) or (tr.side == -1 and ex_l <= tr.target):
                    fill = max(ex_o, tr.target) if tr.side == 1 else min(ex_o, tr.target)
                    rem = 0.5 if tr.half_done else 1.0
                    tr.pnl += tr.side * (fill - tr.entry) * tr.units * rem
                    tr.exit_i, tr.exit_reason = i, "target"
            if tr.exit_i is not None:
                open_trades.remove(tr)
                equity += tr.pnl
                if tr.pnl < 0:
                    losses_today += 1

        # --- rule 2: first touch arms (or spends) a level
        for s in touches.get(i, ()):
            if window[i]:
                s.armed_at = i
                armed.append(s)
                funnel["armed"] += 1
            else:
                s.done = True              # first touch outside the windows: spent
                funnel["first touch outside hours"] += 1

        # --- rules 3-6, 8, 9: triggers on armed setups
        still = []
        for s in armed:
            far_break = (c[i] < s.bot) if s.side == 1 else (c[i] > s.top)
            if s.done or (ts - t[s.armed_at]) > pd.Timedelta(minutes=ARM_MINUTES) or not window[i] or far_break:
                s.done = True
                continue
            if choch.get(i) == s.side and i + 1 < len(t):
                funnel["1m CHOCH triggers"] += 1
                j = i + 1
                can = (window[j] and not news[j] and len(open_trades) < MAX_OPEN
                       and losses_today < MAX_DAILY_LOSSES)
                if can:
                    entry = ao[j] if s.side == 1 else o[j]     # buy at the ask, sell at the bid
                    if version == 2:
                        f = max(1.0, atr[i] / 1.00) if not np.isnan(atr[i]) else 1.0
                        pad, max_stop = STOP_PAD * f, MAX_STOP * f
                        if s.side == 1:
                            stop = l[s.armed_at:i + 1].min() - pad     # below the 1m swing
                        else:
                            stop = h[s.armed_at:i + 1].max() + pad     # above the 1m swing
                    else:
                        f, max_stop = 1.0, MAX_STOP
                        stop = s.bot - STOP_PAD if s.side == 1 else s.top + STOP_PAD
                    dist = (entry - stop) * s.side
                    if not (0 < dist <= max_stop):
                        funnel["skip: stop > cap"] += 1
                    if 0 < dist <= max_stop:
                        target = opposing_target(s.tf, s.side, entry, t[j], f)
                        if abs(target - entry) < dist:
                            funnel["skip: target < 1R"] += 1
                        if abs(target - entry) >= dist:
                            risk_usd = equity * RISK
                            tr = Trade(s.tf, s.label, s.side, j, entry, stop, target, dist,
                                       risk_usd / dist, risk_usd, session=sess[j])
                            open_trades.append(tr)
                            funnel["trades"] += 1
                            trades.append(tr)
                            s.done = True
                            continue
                else:
                    funnel["blocked: hours/news/max open/2 losses"] += 1
            still.append(s)
        armed = still
        curve.append(equity)   # realised equity

    run.funnel = funnel
    return trades, np.array(curve), equity0


def report(trades, curve, equity0, label=""):
    if getattr(run, "funnel", None):
        print("  funnel: " + " -> ".join(f"{k} {v:,}" for k, v in run.funnel.items()))
    closed = [tr for tr in trades if tr.exit_i is not None]
    rs = [tr.r for tr in closed]
    print(f"\n=== {label}  {len(closed)} closed trades")
    if len(rs) < 2:
        print("  too few trades to evaluate")
        return
    m, sd = st.mean(rs), st.stdev(rs)
    t_ = m / (sd / math.sqrt(len(rs)))
    peak = np.maximum.accumulate(curve)
    dd = ((curve - peak) / peak).min()
    print(f"  avg {m:+.3f} R/trade   t {t_:+.2f}   win {sum(r > 0 for r in rs) / len(rs):.0%}   "
          f"total {sum(rs):+.1f} R   end equity {curve[-1]:,.0f} (from {equity0:,.0f})   max DD {dd:.1%}")
    from collections import Counter
    print("  exits:", dict(Counter(tr.exit_reason for tr in closed)))
    for key in ("tf", "label", "session"):
        groups = {}
        for tr in closed:
            groups.setdefault(getattr(tr, key), []).append(tr.r)
        print(f"  by {key}: " + "  ".join(f"{k or '?'} n={len(v)} {st.mean(v):+.2f}R" for k, v in sorted(groups.items())))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", help="1-minute bid OHLC CSV with a UTC datetime index")
    ap.add_argument("--stress", action="store_true", help="double spread and slippage")
    a = ap.parse_args()
    raw = pd.read_csv(a.csv, index_col=0, parse_dates=True)
    raw.index = raw.index.tz_localize(None) if raw.index.tz is not None else raw.index
    if "bid_o" in raw.columns:      # OANDA file: real bid and ask
        m1 = raw[["bid_o", "bid_h", "bid_l", "bid_c"]].set_axis(["open", "high", "low", "close"], axis=1)
        ask = raw[["ask_o", "ask_h", "ask_l", "ask_c"]].set_axis(["open", "high", "low", "close"], axis=1)
    else:
        raw.columns = [c.lower() for c in raw.columns]
        m1, ask = raw[["open", "high", "low", "close"]], None
    mult, slip = (2.0, 0.20) if a.stress else (1.0, 0.10)
    trades, curve, eq0 = run(m1, 0.35, slip, ask=ask, spread_mult=mult)
    report(trades, curve, eq0, "STRESS (2x costs)" if a.stress else "BASE costs")
