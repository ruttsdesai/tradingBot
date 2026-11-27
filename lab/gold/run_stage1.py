"""
Stage 1 of docs/GOLD_TEST_PLAN.md: the cleaned EzAlgo on 5 years of spot XAUUSD.

Replays the Pine trade logic bar by bar: signal on a closed bar -> fill at
the next bar's open; exit on the opposite signal or the 4xATR(14) stop; Sell
opens a short (long+short = the pre-registered subject; long-only is
supplementary). A bar-level equity curve gives real drawdown and Sharpe.

Scored against rules committed BEFORE any results:
  1. net per-trade t > 2 at 0.03%/side;  2. positive in both halves;
  3. timing skill on both sides, or Sharpe above buy-and-hold.

Result (2026-10-07): FAIL on every timeframe. Long+short 5-year totals
1h -7%, 4h +24%, daily -14% vs +137% buy-and-hold. Long-only +48..79%, all
below buy-and-hold, and random timing of the same in/out pattern matched it
16-55% of the time.

    python lab/gold/dukascopy.py     # first, until "missing months: none"
    python lab/gold/run_stage1.py
"""

import math
import os
import statistics as st
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ezalgo"))
from common import atr, supertrend           # noqa: E402
import dukascopy                              # noqa: E402

START, END = pd.Timestamp("2021-10-06"), pd.Timestamp("2026-10-06 23:59")
MID = pd.Timestamp("2024-03-01")             # range-bound gold before, bull run after


def resample(df, rule):
    """Gold's trading day is 18:00 -> 17:00 New York. Shift NY time +6h so each
    session starts at 00:00, then bin -- DST-proof, and no orphan Sunday-evening
    'day' (a midnight-UTC cut adds ~52 fake days a year and changes results)."""
    ny = df.index.tz_localize("UTC").tz_convert("America/New_York").tz_localize(None)
    return df.set_axis(ny + pd.Timedelta(hours=6)).resample(rule).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def run(df, cost=0.0001, shorts=True, factor=2.0, n=11, stop_mult=4.0):
    o, h, l, c = (df[k].values for k in ("open", "high", "low", "close"))
    _, bull, bear = supertrend(h, l, c, factor, n)
    a14 = atr(h, l, c, 14)
    bar_ret, in_pos, trades = np.zeros(len(df)), np.zeros(len(df), int), []
    pos, mark, ep, sp, t_in = 0, np.nan, np.nan, np.nan, None
    pend_exit, pend_dir, sig = False, 0, None
    for i in range(len(df)):
        r = 0.0
        if pend_exit or pend_dir:
            if pend_exit and pos:
                r += pos * (o[i] / mark - 1) - cost
                trades.append((t_in, pos, pos * (o[i] / ep - 1) - 2 * cost))
                pos = 0
            if pend_dir and pos == 0:
                pos, ep, mark, t_in = pend_dir, o[i], o[i], df.index[i]
                r -= cost
                sh, sl_, sa = sig
                sp = sl_ - stop_mult * sa if pos == 1 else sh + stop_mult * sa
            pend_exit, pend_dir = False, 0
        if pos and ((pos == 1 and l[i] <= sp) or (pos == -1 and h[i] >= sp)):
            px = min(o[i], sp) if pos == 1 else max(o[i], sp)
            r += pos * (px / mark - 1) - cost
            trades.append((t_in, pos, pos * (px / ep - 1) - 2 * cost))
            pos = 0
        if pos:
            r += pos * (c[i] / mark - 1)
            mark = c[i]
            in_pos[i] = pos
        bar_ret[i] = r
        if bull[i]:
            pend_exit = pend_exit or pos == -1
            if pos != 1:
                pend_dir = 1
        if bear[i]:
            pend_exit = pend_exit or pos == 1
            if shorts and pos != -1:
                pend_dir = -1
        if pend_dir:
            sig = (h[i], l[i], a14[i])
    return pd.Series(bar_ret, df.index), pd.Series(in_pos, df.index), trades


def win(s):
    return s[(s.index >= START) & (s.index <= END)]


def curve(r, years):
    eq = (1 + r).cumprod()
    sh = r.mean() / r.std() * math.sqrt(len(r) / years) if r.std() > 0 else 0.0
    return eq.iloc[-1] - 1, eq.iloc[-1] ** (1 / years) - 1, sh, (eq / eq.cummax() - 1).min()


def tstat(x):
    return st.mean(x) / (st.stdev(x) / math.sqrt(len(x))) if len(x) > 2 else float("nan")


if __name__ == "__main__":
    h1 = dukascopy.load()
    gap = dukascopy.missing_months(h1, today=END.date())
    if gap:
        sys.exit(f"REFUSING TO RUN: missing months {gap}. Run lab/gold/dukascopy.py first.")
    frames = {"1-hour": h1, "4-hour": resample(h1, "4h"), "Daily": resample(h1, "1D")}
    years = (END - START).days / 365.25
    bh = win(frames["Daily"].close.pct_change().fillna(0))
    tot, cg, sh, dd = curve(bh, years)
    print(f"\nXAUUSD {START.date()} -> {END.date()}   buy & hold: {tot:+.0%}, CAGR {cg:+.1%}, "
          f"Sharpe {sh:.2f}, max DD {dd:+.0%}\n")
    print(f"  {'':<34}{'total':>8}{'CAGR':>8}{'Sharpe':>8}{'maxDD':>8}{'trades':>8}")
    for tf, df in frames.items():
        for shorts in (True, False):
            for cost in (0.0001, 0.0003):
                r, _, tr = run(df, cost=cost, shorts=shorts)
                tot, cg, sh, dd = curve(win(r), years)
                n = sum(1 for t in tr if START <= t[0] <= END)
                lab = f"{tf}, {'long+short' if shorts else 'long-only'}, {cost * 100:.2f}%/side"
                print(f"  {lab:<34}{tot:>+8.0%}{cg:>+8.1%}{sh:>8.2f}{dd:>+8.0%}{n:>8}")

    print("\nPRE-REGISTERED RULES (long+short):")
    for tf, df in frames.items():
        _, _, tr = run(df, cost=0.0003, shorts=True)
        t1 = tstat([t[2] for t in tr if START <= t[0] <= END])
        r, _, _ = run(df, cost=0.0001, shorts=True)
        halves = []
        for a, b in ((START, MID), (MID, END)):
            rr = r[(r.index >= a) & (r.index < b)]
            halves.append((1 + rr).prod() ** (365.25 / (b - a).days) - 1)
        d = win(df)
        br = (d.close / d.close.shift(1) - 1).fillna(0)
        _, p, _ = run(df, cost=0.0, shorts=True)
        p = win(p).shift(1).fillna(0)
        u = br.mean()
        lsk, ssk = br[p == 1].mean() - u, u - br[p == -1].mean()
        sh_ = curve(win(r), years)[2]
        print(f"  {tf:<8} rule1 t={t1:+.2f} {'PASS' if t1 > 2 else 'fail'} | "
              f"rule2 halves {halves[0]:+.1%} / {halves[1]:+.1%} {'PASS' if min(halves) > 0 else 'fail'} | "
              f"rule3 skill {lsk * 1e4:+.2f}/{ssk * 1e4:+.2f}bp, Sharpe {sh_:.2f}")

    print("\nCONTROL (long-only): same in/out pattern slid to 1,000 random start points")
    rng = np.random.default_rng(7)
    for tf, df in frames.items():
        d = win(df)
        br = (d.close / d.close.shift(1) - 1).fillna(0).values
        _, p, _ = run(df, cost=0.0, shorts=False)
        p = win(p).shift(1).fillna(0).values
        real = np.sum(p * br)
        sims = np.array([np.sum(np.roll(p, k) * br)
                         for k in rng.integers(len(p) // 20, len(p) - len(p) // 20, 1000)])
        print(f"  {tf:<8} real {real * 100:+6.1f}%  random median {np.median(sims) * 100:+6.1f}%  "
              f"random as good or better {(sims >= real).mean():.0%} of the time")
