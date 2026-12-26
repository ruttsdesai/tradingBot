"""
EzAlgo on NSE large caps: does its Buy/Sell signal have an edge?

A. 5-minute intraday: long on Buy, short on Sell, flat by 15:10 IST, no new
   entries after 15:00. Signal at bar close, fill at the NEXT bar's open.
B. Daily long-only (buy on Buy, exit on Sell) vs buying and holding.

Result when first run (2026-10, 20 tickers): 5m gross -0.4bp/trade (no
signal at all), net -10.4bp at 0.05%/side (t = -12.5); daily long-only
+0.1%/yr vs +5.8%/yr buy-and-hold, beating it on 4 of 20 stocks.

    python lab/ezalgo/run_nse.py
"""

import math
import statistics as st

import numpy as np

from common import atr, load_nse, supertrend

INTRADAY_COST = 0.0005   # Dhan MIS, per side
DELIVERY_COST = 0.0011   # STT 0.1% each side + stamp/exchange


def intraday(df, cost, sens=2.0, sl_tp=False):
    o, h, l, c = (df[k].values for k in ("open", "high", "low", "close"))
    _, bull, bear = supertrend(h, l, c, sens, 11)
    a14 = atr(h, l, c, 14)
    mins = np.array([t.hour * 60 + t.minute for t in df.index])
    day = np.array([t.date() for t in df.index])
    trades, pos, ep, sp, tp = [], 0, 0.0, 0.0, 0.0
    for i in range(1, len(df) - 1):
        if pos and sl_tp:     # the script's own levels: 4xATR stop, TP1 = 0.7R
            hit = None
            if pos == 1:
                hit = sp if l[i] <= sp else (tp if h[i] >= tp else None)
            else:
                hit = sp if h[i] >= sp else (tp if l[i] <= tp else None)
            if hit is not None:
                trades.append(pos * (hit - ep) / ep - 2 * cost)
                pos = 0
        if pos and (mins[i] >= 15 * 60 + 10 or day[i + 1] != day[i]):
            trades.append(pos * (c[i] - ep) / ep - 2 * cost)
            pos = 0
            continue
        sig = 1 if bull[i] else (-1 if bear[i] else 0)
        if sig and sig != pos and day[i + 1] == day[i]:
            if pos:
                trades.append(pos * (o[i + 1] - ep) / ep - 2 * cost)
                pos = 0
            if mins[i] < 15 * 60:
                pos, ep = sig, o[i + 1]
                if sl_tp:
                    stop = (l[i] - 4 * a14[i]) if sig == 1 else (h[i] + 4 * a14[i])
                    sp, tp = stop, c[i] + (c[i] - stop) * 0.7
    return trades


def daily_long(df, cost, sens=2.0):
    o, h, l, c = (df[k].values for k in ("open", "high", "low", "close"))
    _, bull, bear = supertrend(h, l, c, sens, 11)
    trades, pos, ep = [], 0, 0.0
    for i in range(1, len(df) - 1):
        if bull[i] and not pos:
            pos, ep = 1, o[i + 1]
        elif bear[i] and pos:
            trades.append((o[i + 1] - ep) / ep - 2 * cost)
            pos = 0
    return trades


def stats(r, label):
    m, s = st.mean(r), st.stdev(r)
    t = m / (s / math.sqrt(len(r)))
    w = sum(1 for x in r if x > 0) / len(r)
    print(f"  {label:<40} n={len(r):>5}  mean {m*1e4:+7.2f}bp  t {t:+6.2f}  win {w:5.1%}")


if __name__ == "__main__":
    m5, d1 = load_nse("5m"), load_nse("1d")
    print(f"\n5m: {len(m5)} tickers, 1d: {len(d1)} tickers")

    print("\nA. 5-MINUTE INTRADAY (long+short, flat by 15:10)")
    stats(sum((intraday(d, 0.0) for d in m5.values()), []), "gross")
    stats(sum((intraday(d, INTRADAY_COST) for d in m5.values()), []), "net 0.05%/side")
    stats(sum((intraday(d, INTRADAY_COST, sl_tp=True) for d in m5.values()), []), "net, exits at script's SL / TP1")
    print("  'Sensitivity' sweep (net):")
    for s in (1.0, 2.0, 3.0, 4.0, 6.0):
        stats(sum((intraday(d, INTRADAY_COST, sens=s) for d in m5.values()), []), f"  sens = {s}")

    print("\nB. DAILY long-only vs buy & hold (5 years, delivery costs)")
    cagr = lambda x: (1 + x) ** (1 / 5.0) - 1
    rows = []
    for name, df in d1.items():
        tr = daily_long(df, DELIVERY_COST)
        strat = np.prod([1 + x for x in tr]) - 1
        bh = df.close.values[-1] / df.open.values[1] - 1 - 2 * DELIVERY_COST
        rows.append((name, cagr(strat), cagr(bh)))
    for n, s_, b in sorted(rows, key=lambda r: r[1] - r[2]):
        print(f"  {n:<15}{s_:>+8.1%}  vs B&H {b:>+8.1%}")
    print(f"  average: strategy {np.mean([r[1] for r in rows]):+.1%}/yr vs "
          f"buy&hold {np.mean([r[2] for r in rows]):+.1%}/yr "
          f"(beat B&H on {sum(r[1] > r[2] for r in rows)}/{len(rows)})")
