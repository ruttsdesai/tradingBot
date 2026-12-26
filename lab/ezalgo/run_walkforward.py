"""
Walk-forward "optimisation" of the EzAlgo signal: is there a setting that works?

160 settings per timeframe (factor x ATR length x band source x 200-EMA trend
filter). Data split by date: first 60% train, last 40% test. The best TRAIN
setting is judged on TEST only. Two diagnostics:
  * share of settings positive on test, and the best test result;
  * correlation of test result with trade count -- if "better" simply means
    "trades less", optimisation is only choosing how often to pay costs.

Result when first run (2026-10, 20 NSE tickers): no setting was positive on
held-out data with significance on 5m/15m/60m/daily. On 5m, corr(test t,
trades) = -0.96 and the signal's gross edge was 0.0bp. Re-run 2026-11 on a
newer window: 5m still dead (1% of settings positive, corr -0.97); 15m/60m
about half the settings positive, median ~0, best test t +2.10 -- a coin
flip across 160 tries, not an edge (the bar for 160 settings is far above 2).

    python lab/ezalgo/run_walkforward.py
"""

import itertools
import math
import statistics as st

import numpy as np
import pandas as pd

from common import load_nse, resample_nse, supertrend

GRID = list(itertools.product((1, 1.5, 2, 2.5, 3, 4, 5, 6), (7, 10, 14, 20, 30),
                              ("close", "hl2"), (False, True)))


def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().values


def run_intraday(df, sig, cost, filt, lo_i, hi_i):
    bull, bear = sig
    o, c = df.open.values, df.close.values
    e200 = ema(c, 200)
    mins = np.array([t.hour * 60 + t.minute for t in df.index])
    day = np.array([t.date() for t in df.index])
    tr, pos, ep = [], 0, 0.0
    for i in range(max(1, lo_i), min(hi_i, len(df) - 1)):
        last = mins[i] >= 15 * 60 + 10 or day[i + 1] != day[i] or i == hi_i - 1
        if pos and last:
            tr.append(pos * (c[i] - ep) / ep - 2 * cost)
            pos = 0
            continue
        s = 1 if bull[i] else (-1 if bear[i] else 0)
        if s and s != pos:
            if pos:
                tr.append(pos * (o[i + 1] - ep) / ep - 2 * cost)
                pos = 0
            ok = (not filt) or (s == 1 and c[i] >= e200[i]) or (s == -1 and c[i] <= e200[i])
            if mins[i] < 15 * 60 and ok:
                pos, ep = s, o[i + 1]
    return tr


def run_daily(df, sig, cost, filt, lo_i, hi_i):
    """Long-only; returns daily strategy returns (for a Sharpe)."""
    bull, bear = sig
    c = df.close.values
    e200 = ema(c, 200)
    r, pos = [], 0
    for i in range(max(1, lo_i), min(hi_i, len(df) - 1)):
        new = pos
        if bull[i] and (not filt or c[i] > e200[i]):
            new = 1
        if bear[i]:
            new = 0
        ret = (c[i + 1] / c[i] - 1) if new else 0.0
        if new != pos:
            ret -= cost
        r.append(ret)
        pos = new
    return r


def tstat(x):
    return st.mean(x) / (st.stdev(x) / math.sqrt(len(x))) if len(x) > 2 and st.stdev(x) > 0 else 0.0


def sharpe(r):
    return st.mean(r) / st.stdev(r) * math.sqrt(250) if len(r) > 2 and st.stdev(r) > 0 else 0.0


def study(name, data, mode, cost):
    dates = sorted(set(d for df in data.values() for d in df.index.normalize()))
    cut = dates[int(len(dates) * 0.6)]
    cache = {}
    for t, df in data.items():
        h, l, c = df.high.values, df.low.values, df.close.values
        for f, n, src in {g[:3] for g in GRID}:
            _, bull, bear = supertrend(h.copy(), l.copy(), c.copy(), f, n, src)
            cache[(t, f, n, src)] = (bull, bear)
    fn = run_intraday if mode == "intraday" else run_daily
    score = tstat if mode == "intraday" else sharpe
    rows = []
    for f, n, src, filt in GRID:
        a, b = [], []
        for t, df in data.items():
            k = int(np.searchsorted(df.index.normalize(), cut))
            a += fn(df, cache[(t, f, n, src)], cost, filt, 0, k)
            b += fn(df, cache[(t, f, n, src)], cost, filt, k, len(df))
        if len(a) >= 30 and len(b) >= 20:
            rows.append(dict(f=f, n=n, src=src, filt=filt, train=score(a), test=score(b), trades=len(b)))
    best = max(rows, key=lambda r: r["train"])
    test = [r["test"] for r in rows]
    print(f"\n=== {name}: {len(rows)} settings, split at {cut.date()}")
    print(f"  best on train: factor={best['f']} atr={best['n']} src={best['src']} trend={best['filt']}"
          f"  -> train {best['train']:+.2f}, TEST {best['test']:+.2f}")
    print(f"  test across all settings: median {np.median(test):+.2f}, best {max(test):+.2f}, "
          f"positive {sum(x > 0 for x in test) / len(test):.0%}")
    if mode == "intraday":   # daily mode scores daily returns, so there is no trade count to compare
        print(f"  corr(test, trade count) = {np.corrcoef(test, [r['trades'] for r in rows])[0, 1]:+.2f}")


if __name__ == "__main__":
    m5 = load_nse("5m")
    study("5-MINUTE", m5, "intraday", 0.0005)
    study("15-MINUTE", {t: resample_nse(d, "15min") for t, d in m5.items()}, "intraday", 0.0005)
    study("60-MINUTE", {t: resample_nse(d, "60min") for t, d in m5.items()}, "intraday", 0.0005)
    study("DAILY long-only", load_nse("1d"), "daily", 0.0011)
