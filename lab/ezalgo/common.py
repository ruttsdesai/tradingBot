"""
Shared code for testing the EzAlgo indicator (tradingview/ezalgo_cleaned.pine).

The indicator's Buy/Sell signal is a Supertrend: ATR(11) x 2, with the bands
centred on CLOSE (the original script's quirk) or on hl2 (the textbook
version). This is a line-for-line port of the Pine function, including its
use of nz() on the previous band.

Recreated 2026-11 from the analysis session after the original scratchpad
copies were lost to a container restart. Logic is unchanged.
"""

import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

CACHE = os.path.join(ROOT, "data", "ezalgo_cache")

# 20 NSE large caps used for the original EzAlgo review.
NSE_TICKERS = [
    "HDFCBANK.NS", "ICICIBANK.NS", "KOTAKBANK.NS", "AXISBANK.NS", "SBIN.NS",
    "TCS.NS", "INFY.NS", "WIPRO.NS", "MARUTI.NS", "M&M.NS", "SUNPHARMA.NS",
    "CIPLA.NS", "HINDUNILVR.NS", "ITC.NS", "TATASTEEL.NS", "RELIANCE.NS",
    "ULTRACEMCO.NS", "BAJFINANCE.NS", "ASIANPAINT.NS", "LT.NS",
]


def rma(x, n):
    """Wilder's moving average, seeded with a simple mean (Pine's ta.rma)."""
    out = np.full(len(x), np.nan)
    s = 0.0
    for i, v in enumerate(x):
        if i < n - 1:
            s += v
        elif i == n - 1:
            out[i] = (s + v) / n
        else:
            out[i] = out[i - 1] + (v - out[i - 1]) / n
    return out


def atr(h, l, c, n):
    pc = np.r_[np.nan, c[:-1]]
    tr = np.nanmax(np.c_[h - l, np.abs(h - pc), np.abs(l - pc)], axis=1)
    tr[0] = h[0] - l[0]
    return rma(tr, n)


def supertrend(h, l, c, factor=2.0, n=11, src="close"):
    """Return (line, bull, bear): bull/bear are the crossover/crossunder bars."""
    a = atr(h, l, c, n)
    s = c if src == "close" else (h + l) / 2
    up = s + factor * a
    lo = s - factor * a
    line = np.full(len(c), np.nan)
    for i in range(len(c)):
        if i > 0:
            plo = 0.0 if np.isnan(lo[i - 1]) else lo[i - 1]
            pup = 0.0 if np.isnan(up[i - 1]) else up[i - 1]
            if not (lo[i] > plo or c[i - 1] < plo):
                lo[i] = plo
            if not (up[i] < pup or c[i - 1] > pup):
                up[i] = pup
        if i == 0 or np.isnan(a[i - 1]):
            d = 1
        elif line[i - 1] == up[i - 1]:
            d = -1 if c[i] > up[i] else 1
        else:
            d = 1 if c[i] < lo[i] else -1
        line[i] = lo[i] if d == -1 else up[i]
    pc, ps = np.r_[np.nan, c[:-1]], np.r_[np.nan, line[:-1]]
    bull = (c > line) & (pc <= ps)
    bear = (c < line) & (pc >= ps)
    return line, bull, bear


def load_nse(kind="5m", tickers=NSE_TICKERS, refresh=False):
    """Fetch-and-cache NSE bars. kind: '5m' (55 days) or '1d' (5 years)."""
    from data.stocks import fetch_intraday_data, fetch_stock_data

    os.makedirs(CACHE, exist_ok=True)
    out = {}
    for t in tickers:
        p = os.path.join(CACHE, f"{t.replace('&', 'and')}_{kind}.csv")
        if os.path.exists(p) and not refresh:
            df = pd.read_csv(p, index_col=0, parse_dates=True)
        else:
            df = (fetch_stock_data(t, years=5, interval="1d") if kind == "1d"
                  else fetch_intraday_data(t, interval="5m", days=55))
            if df is None or len(df) < 50:
                print(f"  [skip] no data for {t}")
                continue
            df.to_csv(p)
        df.columns = [c.lower() for c in df.columns]
        out[t] = df[["open", "high", "low", "close"]].dropna()
    return out


def resample_nse(df, rule):
    """5m NSE bars -> 15m/60m, anchored to the 09:15 open."""
    return df.resample(rule, offset="15min").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
