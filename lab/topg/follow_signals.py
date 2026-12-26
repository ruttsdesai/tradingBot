"""
TOPG version 3 (exploratory): follow every BUY / SELL zone the indicator draws on
15m and 1H, limit entry at the zone's near edge, stop beyond the far edge + $0.60,
target 2R, no other filters. Rules: docs/TOPG_BOT_SPEC.md, "Version 3".

    python lab/topg/follow_signals.py [oanda_csv]
"""

import math
import os
import statistics as st
import sys
from collections import Counter

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import backtest as bt  # noqa: E402
from run_stage2 import load  # noqa: E402

PAD, RR, CH = 0.60, 2.0, 20_000


def all_zones(bid):
    out = []
    for tf in ("15min", "60min"):
        bars = bt.resample(bid, tf)
        step = pd.Timedelta(tf)
        idx = bars.index
        for lv in bt.engine_on(bars, tf).all_levels:
            if lv.side not in (1, -1) or not (lv.top > lv.bot):
                continue
            for start, end in lv.windows:
                out.append((tf, lv.side, lv.top, lv.bot, lv.txt.replace("BUY ", "").replace("SELL ", ""),
                            idx[start] + step, (idx[end] + step) if end is not None else None))
    return out


def first(mask_fn, k, stop_at):
    """First index >= k (< stop_at) where mask_fn(slice) is true, searched in chunks."""
    while k < stop_at:
        e = min(k + CH, stop_at)
        m = mask_fn(k, e)
        if m.any():
            return k + int(m.argmax())
        k = e
    return None


def simulate(bid, ask, zones, spread_mult=1.0, slip=0.10):
    t = bid.index.values
    bo, bh, bl = (bid[k].to_numpy(float) for k in ("open", "high", "low"))
    ao, ah, al = (ask[k].to_numpy(float) for k in ("open", "high", "low"))
    ao, ah, al = bo + (ao - bo) * spread_mult, bh + (ah - bh) * spread_mult, bl + (al - bl) * spread_mult
    n = len(t)
    funnel, trades = Counter(), []
    for tf, side, top, bot, label, a_from, a_to in zones:
        funnel["zones"] += 1
        a0 = int(np.searchsorted(t, np.datetime64(a_from), "left"))
        a1 = int(np.searchsorted(t, np.datetime64(a_to), "left")) if a_to is not None else n
        if side == 1:     # buy limit at the top of the zone, filled at the ask
            j = first(lambda k, e: al[k:e] <= top, a0, a1)
            if j is None:
                funnel["never reached"] += 1; continue
            entry = min(ao[j], top); stop = bot - PAD
        else:             # sell limit at the bottom of the zone, filled at the bid
            j = first(lambda k, e: bh[k:e] >= bot, a0, a1)
            if j is None:
                funnel["never reached"] += 1; continue
            entry = max(bo[j], bot); stop = top + PAD
        risk = (entry - stop) * side
        if risk <= 0:     # gapped straight through the stop
            funnel["gapped past stop"] += 1; continue
        target = entry + RR * risk * side
        if side == 1:
            s = first(lambda k, e: bl[k:e] <= stop, j, n)
            g = first(lambda k, e: bh[k:e] >= target, j + 1, n)
        else:
            s = first(lambda k, e: ah[k:e] >= stop, j, n)
            g = first(lambda k, e: al[k:e] <= target, j + 1, n)
        if s is None and g is None:
            funnel["still open at end"] += 1; continue
        if g is None or (s is not None and s <= g):
            px = (min(bo[s], stop) - slip) if side == 1 else (max(ao[s], stop) + slip)
            x, why = s, "stop"
        else:
            px, x, why = target, g, "target"
        trades.append(dict(tf=tf, side=side, label=label, entry_t=t[j], exit_t=t[x],
                           r=(px - entry) * side / risk, risk=risk, why=why))
        funnel["trades"] += 1
    return pd.DataFrame(trades), funnel


def tstat(x):
    return st.mean(x) / (st.stdev(x) / math.sqrt(len(x))) if len(x) > 2 and st.stdev(x) > 0 else float("nan")


def summary(df, title):
    r = df.r.tolist()
    eq = (1 + 0.005 * df.sort_values("exit_t").r).cumprod()
    dd = float((eq / eq.cummax() - 1).min())
    print(f"\n=== {title}: {len(r):,} trades")
    print(f"  avg {st.mean(r):+.3f} R/trade   t {tstat(r):+.2f}   win {np.mean([x > 0 for x in r]):.1%}"
          f"   total {sum(r):+,.0f} R   max DD at 0.5% risk {dd:.1%}   median risk ${df.risk.median():.2f}")
    for col in ("tf", "label"):
        print(f"  by {col}: " + "  ".join(f"{k} n={len(g)} {g.r.mean():+.2f}R" for k, g in df.groupby(col)))
    yr = pd.to_datetime(df.entry_t).dt.year
    print("  by year: " + "  ".join(f"{y} n={len(g)} {g.r.mean():+.2f}R/{(g.r > 0).mean():.0%}w"
                                    for y, g in df.groupby(yr)))
    return r, dd


def main(path):
    bid, ask = load(path)
    print(f"Data: {len(bid):,} one-minute candles, {bid.index[0]:%d %b %Y} -> {bid.index[-1]:%d %b %Y}")
    zones = all_zones(bid)
    base, fb = simulate(bid, ask, zones)
    print("funnel:", dict(fb))
    rb, dd = summary(base, "BASE (real bid/ask, +$0.10 stop slippage)")
    stress, fs = simulate(bid, ask, zones, 2.0, 0.20)
    rs, _ = summary(stress, "STRESS (spread x2, slippage x2)")
    free, _ = simulate(bid, ask, zones, 0.0, 0.0)
    summary(free, "DIAGNOSTIC ONLY: zero spread, zero slippage (breakeven win rate 33.3%)")
    mid = bid.index[0] + (bid.index[-1] - bid.index[0]) / 2
    et = pd.to_datetime(base.entry_t)
    h1, h2 = base.r[et < mid].tolist(), base.r[et >= mid].tolist()
    rules = [
        ("1. At least 100 closed trades", len(rb) >= 100, f"{len(rb):,}"),
        ("2. Avg R > 0 with t > 2 (base)", st.mean(rb) > 0 and tstat(rb) > 2,
         f"{st.mean(rb):+.3f} R, t {tstat(rb):+.2f}"),
        ("3. Positive at double costs", st.mean(rs) > 0, f"{st.mean(rs):+.3f} R"),
        ("4. Positive in both halves", st.mean(h1) > 0 and st.mean(h2) > 0,
         f"{st.mean(h1):+.3f} R (n={len(h1)}) / {st.mean(h2):+.3f} R (n={len(h2)})"),
        ("5. Max drawdown <= 15%", dd >= -0.15, f"{dd:.1%}"),
    ]
    print("\n========== VERDICT (exploratory) ==========")
    for name, ok, d in rules:
        print(f"  {'PASS' if ok else 'FAIL'}  {name:<34} {d}")
    print(f"\n  V3: {'all five pass -> demo account only' if all(o for _, o, _ in rules) else 'FAILED'}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                            "..", "..", "data", "gold_cache", "oanda_xauusd_m1.csv"))
