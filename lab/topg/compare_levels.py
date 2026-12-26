"""
Stage 1 check: list the levels the Python port draws, for comparison with the
RM's Jadu Tona indicator on a TradingView chart.

The indicator declares calc_bars_count=500, so TradingView only calculates it on
the last 500 candles. This script does the same: it runs the engine on the last
500 candles ending at --end, then prints the zones still on the chart (active,
plus recently tapped ones), with times in the chart's timezone.

Data: Dukascopy 1-minute bid candles (data/gold_cache/raw/m_*.bi5), resampled.
TradingView's OANDA feed differs from Dukascopy by a few cents, so an occasional
mismatch on a marginal candle is expected; systematic differences are bugs.

    python lab/topg/compare_levels.py --tf 15min --end "2026-12-24 18:00"
"""

import argparse
import datetime as dt
import glob
import lzma
import os
import struct
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from structure import KIND_NAME, run_engine  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "data", "gold_cache", "raw")


def load_minutes() -> pd.DataFrame:
    rows = []
    for f in sorted(glob.glob(os.path.join(RAW, "m_*.bi5"))):
        y, m, d = map(int, os.path.basename(f)[2:-4].split("_"))
        raw = lzma.decompress(open(f, "rb").read())
        t0 = dt.datetime(y, m, d)
        for k in range(0, len(raw) - 23, 24):
            s, o, c, l, h, v = struct.unpack(">iiiiif", raw[k:k + 24])
            if v > 0:
                rows.append((t0 + dt.timedelta(seconds=s), o / 1e3, h / 1e3, l / 1e3, c / 1e3))
    df = pd.DataFrame(rows, columns=["t", "open", "high", "low", "close"]).set_index("t").sort_index()
    return df[~df.index.duplicated()]


def resample(m1: pd.DataFrame, rule: str) -> pd.DataFrame:
    return m1.resample(rule).agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", default="15min", help="15min, 60min, 1min ...")
    ap.add_argument("--end", default=None, help="last candle (UTC), default = latest")
    ap.add_argument("--bars", type=int, default=500, help="TradingView calc_bars_count")
    ap.add_argument("--tz", default="Asia/Kolkata", help="chart timezone for printing")
    a = ap.parse_args()

    bars = resample(load_minutes(), a.tf)
    if a.end:
        bars = bars[bars.index <= pd.Timestamp(a.end)]
    bars = bars.iloc[-a.bars:]
    eng = run_engine(bars, a.tf)
    t = bars.index.tz_localize("UTC").tz_convert(a.tz)
    fmt = lambda i: t[i].strftime("%d %b %H:%M")

    print(f"{len(bars)} x {a.tf} candles, {fmt(0)} -> {fmt(len(bars) - 1)} ({a.tz})")
    print(f"structure events: {sum(e.kind == 'CHOCH' for e in eng.events)} CHOCH, "
          f"{sum(e.kind == 'BOS' for e in eng.events)} BOS, {sum(e.kind == 'ISS' for e in eng.events)} ISS\n")
    print("ZONES ON THE CHART NOW (as TradingView should draw them):")
    print(f"  {'label':<18}{'A+':<4}{'zone':<22}{'from candle':<15}{'made at':<15}status")
    shown = [lv for lv in eng.levels if not lv.deleted]
    for lv in sorted(shown, key=lambda x: -x.born)[:40]:
        st = "active" if lv.active else f"tapped {fmt(lv.right)}"
        print(f"  {lv.txt:<18}{'A+' if lv.aplus else '':<4}{lv.bot:>9.2f} - {lv.top:<9.2f} "
              f"{fmt(lv.left):<15}{fmt(lv.born):<15}{st}")
    print("\nlast 8 structure events:")
    for ev in eng.events[-8:]:
        print(f"  {fmt(ev.bar)}  {'bullish' if ev.side > 0 else 'bearish'} {ev.kind}{' (dual)' if ev.dual else ''}")
