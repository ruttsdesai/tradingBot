"""
Stage 2: run the pre-registered TOPG backtest on OANDA data and score it against
the five pass criteria written into docs/TOPG_BOT_SPEC.md on 26 Dec 2026, before
any result existed. Any miss = FAIL = stop (no tuning to rescue it).

    python lab/topg/run_stage2.py data/gold_cache/oanda_xauusd_m1.csv
"""

import math
import os
import statistics as st
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import backtest as bt  # noqa: E402


def load(path):
    raw = pd.read_csv(path, index_col=0, parse_dates=True)
    if raw.index.tz is not None:
        raw.index = raw.index.tz_localize(None)
    raw = raw[~raw.index.duplicated()].sort_index()
    bid = raw[["bid_o", "bid_h", "bid_l", "bid_c"]].set_axis(["open", "high", "low", "close"], axis=1)
    ask = raw[["ask_o", "ask_h", "ask_l", "ask_c"]].set_axis(["open", "high", "low", "close"], axis=1)
    return bid, ask


def tstat(x):
    return st.mean(x) / (st.stdev(x) / math.sqrt(len(x))) if len(x) > 2 and st.stdev(x) > 0 else float("nan")


def main(path, version=1):
    bid, ask = load(path)
    print(f"RULES: version {version}")
    print(f"Data: {len(bid):,} one-minute candles, {bid.index[0]:%d %b %Y} -> {bid.index[-1]:%d %b %Y}")
    sp = (ask["close"] - bid["close"])
    print(f"Real spread: median ${sp.median():.2f}, 90th pct ${sp.quantile(.9):.2f}")

    base, curve, eq0 = bt.run(bid, slip=0.10, ask=ask, spread_mult=1.0, version=version)
    funnel_base = dict(bt.run.funnel)
    bt.report(base, curve, eq0, "BASE costs (real bid/ask, +$0.10 stop slippage)")
    stress, curve_s, _ = bt.run(bid, slip=0.20, ask=ask, spread_mult=2.0, version=version)
    bt.report(stress, curve_s, eq0, "STRESS (spread x2, slippage x2)")

    rb = [t.r for t in base if t.exit_i is not None]
    rs = [t.r for t in stress if t.exit_i is not None]
    mid = bid.index[0] + (bid.index[-1] - bid.index[0]) / 2
    idx = bid.index
    h1 = [t.r for t in base if t.exit_i is not None and idx[t.entry_i] < mid]
    h2 = [t.r for t in base if t.exit_i is not None and idx[t.entry_i] >= mid]
    peak = pd.Series(curve).cummax()
    dd = float(((pd.Series(curve) - peak) / peak).min())

    def m(x):
        return st.mean(x) if x else float("nan")

    rules = [
        ("1. At least 100 closed trades", len(rb) >= 100, f"{len(rb)} trades"),
        ("2. Avg R per trade > 0 with t > 2 (base)", bool(rb) and m(rb) > 0 and tstat(rb) > 2,
         f"avg {m(rb):+.3f} R, t {tstat(rb):+.2f}"),
        ("3. Still positive at double costs", bool(rs) and m(rs) > 0, f"avg {m(rs):+.3f} R ({len(rs)} trades)"),
        ("4. Positive in both halves", bool(h1) and bool(h2) and m(h1) > 0 and m(h2) > 0,
         f"before {mid:%d %b %Y}: {m(h1):+.3f} R (n={len(h1)}); after: {m(h2):+.3f} R (n={len(h2)})"),
        ("5. Max drawdown <= 15% at 0.5% risk", dd >= -0.15, f"{dd:.1%}"),
    ]
    print("\n================ PRE-REGISTERED VERDICT ================")
    for name, ok, detail in rules:
        print(f"  {'PASS' if ok else 'FAIL'}  {name:<42} {detail}")
    verdict = all(ok for _, ok, _ in rules)
    print(f"\n  STAGE 2: {'PASSED -> Stage 3 (demo account)' if verdict else 'FAILED -> stop, no tuning'}")
    print("  funnel (base):", " -> ".join(f"{k} {v:,}" for k, v in funnel_base.items()))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="?", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                           "..", "..", "data", "gold_cache", "oanda_xauusd_m1.csv"))
    ap.add_argument("--version", type=int, default=1, choices=(1, 2))
    a = ap.parse_args()
    main(a.csv, a.version)
