"""
Spot XAUUSD hourly bars from Dukascopy's free public datafeed.

Why Dukascopy: Yahoo dropped spot XAUUSD (only COMEX futures, which jump at
each contract roll), Stooq sits behind a JS bot-check, FXCM's archive has no
gold, and Binance PAXG tracks spot too loosely for hourly work (hourly
return correlation 0.69 vs spot).

Format: each month is one LZMA-compressed .bi5 file of 24-byte big-endian
records -- int32 seconds-from-start, int32 open, close, low, high (price x
1000), float32 volume. Months in URLs are 0-indexed. The current month only
exists as per-day MINUTE files, which are folded into hours here.

Dukascopy rate-limits hard (HTTP 429). This fetcher never saves an error
body as data (an earlier version did, silently corrupting 42 files), checks
every file decodes before keeping it, and backs off up to minutes between
retries. A full 5-year fetch can take an hour. Re-running resumes.

    python lab/gold/dukascopy.py            # fetch Apr 2021 -> today
"""

import datetime as dt
import glob
import lzma
import os
import struct
import sys
import time
import urllib.error
import urllib.request

import pandas as pd

BASE = "https://datafeed.dukascopy.com/datafeed/XAUUSD"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "data", "gold_cache", "raw")
START = dt.date(2021, 4, 1)


def _valid(blob):
    try:
        return len(blob) > 0 and len(lzma.decompress(blob)) % 24 == 0
    except lzma.LZMAError:
        return False


def _fetch(url, path, tries=8):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return True
    for k in range(1, tries + 1):
        try:
            with urllib.request.urlopen(url, timeout=40) as r:
                blob = r.read()
            if _valid(blob):
                with open(path, "wb") as fh:
                    fh.write(blob)
                return True
            status = "undecodable"
        except urllib.error.HTTPError as e:
            if e.code == 404:          # genuinely no data (e.g. a holiday)
                return False
            status = f"HTTP {e.code}"
        except Exception as e:         # noqa: BLE001 -- dropped connections
            status = type(e).__name__
        wait = 30 * k
        print(f"  retry {os.path.basename(path)} ({status}), waiting {wait}s", flush=True)
        time.sleep(wait)
    return False


def fetch(today=None):
    today = today or dt.date.today()
    os.makedirs(RAW, exist_ok=True)
    y, m = START.year, START.month
    while (y, m) < (today.year, today.month):
        _fetch(f"{BASE}/{y}/{m - 1:02d}/BID_candles_hour_1.bi5", os.path.join(RAW, f"h_{y}_{m:02d}.bi5"))
        time.sleep(3)
        m += 1
        if m == 13:
            y, m = y + 1, 1
    d = dt.date(today.year, today.month, 1)
    while d < today:
        _fetch(f"{BASE}/{d.year}/{d.month - 1:02d}/{d.day:02d}/BID_candles_min_1.bi5",
               os.path.join(RAW, f"m_{d:%Y_%m_%d}.bi5"))
        time.sleep(3)
        d += dt.timedelta(days=1)


def _decode(path, t0):
    raw = lzma.decompress(open(path, "rb").read())
    rows = []
    for i in range(0, len(raw) - 23, 24):
        s, o, c, l, h, v = struct.unpack(">iiiiif", raw[i:i + 24])
        if v > 0:      # drop flat weekend/holiday filler
            rows.append((t0 + dt.timedelta(seconds=s), o / 1e3, h / 1e3, l / 1e3, c / 1e3, v))
    return rows


def load():
    """All cached hourly bars (UTC, naive index), minute files folded in."""
    rows = []
    for f in sorted(glob.glob(os.path.join(RAW, "h_*.bi5"))):
        y, m = map(int, os.path.basename(f)[2:-4].split("_"))
        rows += _decode(f, dt.datetime(y, m, 1))
    cols = ["t", "open", "high", "low", "close", "volume"]
    h = pd.DataFrame(rows, columns=cols).set_index("t")
    mrows = []
    for f in sorted(glob.glob(os.path.join(RAW, "m_*.bi5"))):
        y, m, d = map(int, os.path.basename(f)[2:-4].split("_"))
        mrows += _decode(f, dt.datetime(y, m, d))
    if mrows:
        m1 = pd.DataFrame(mrows, columns=cols).set_index("t")
        mh = m1.resample("1h").agg({"open": "first", "high": "max", "low": "min",
                                    "close": "last", "volume": "sum"}).dropna()
        h = pd.concat([h, mh[~mh.index.isin(h.index)]])
    h = h.sort_index()
    return h[~h.index.duplicated()]


def missing_months(df, today=None):
    today = today or dt.date.today()
    last_full = pd.Period(today, "M") - 1
    have = set(df.index.to_period("M"))
    return [str(p) for p in pd.period_range(pd.Period(START, "M"), last_full, freq="M") if p not in have]


if __name__ == "__main__":
    fetch()
    df = load()
    print(f"{len(df):,} hourly bars  {df.index[0]} -> {df.index[-1]}")
    gap = missing_months(df)
    print("missing months:", gap or "none")
    sys.exit(1 if gap else 0)
