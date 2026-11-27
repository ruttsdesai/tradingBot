"""
Do multiple TP / SL levels help the EzAlgo signal?

Same signal, same next-bar-open fills, same NSE rules; only the exit ladder
changes. R is fixed by the script's reference stop (signal-bar extreme -/+
4 x ATR14), so targets sit at the same prices in every variant. Each partial
exit pays its share of costs.

Result when first run (2026-10): no ladder helps. 5m: every variant within
~1bp/trade of the baseline loss. Daily long-only: every target ladder WORSE
than exiting on the signal. Re-run 2026-11 on a newer window: 5m and 15m
unchanged (all lose ~10-12bp), but on daily the target ladders came out
slightly AHEAD (+42 vs +33bp, t < 2). So the daily ordering depends on the
window and none of it is significant -- the robust finding is "ladders do
not rescue a zero-edge signal", not "targets always hurt". Breakeven-after-TP1 was a no-op on 5m because by the time
TP1 is reached the Supertrend line is already above entry in 95% of trades.

    python lab/ezalgo/run_exit_ladders.py
"""

import math
import statistics as st

import numpy as np

from common import atr, load_nse, resample_nse, supertrend


def sim(df, tps=(), stops=((4.0, 1.0),), be_after_tp1=False, cost=0.0005, nse=True, shorts=True):
    o, h, l, c = (df[k].values for k in ("open", "high", "low", "close"))
    _, bull, bear = supertrend(h, l, c, 2.0, 11)
    a14 = atr(h, l, c, 14)
    bm = np.array([t.hour * 60 + t.minute for t in df.index]) if nse else np.zeros(len(df), int)
    out = []
    st_ = dict(pos=0, rem=0.0, pnl=0.0, ep=0.0)
    stop_lv, tp_lv = [], []
    pend_exit, pend_dir, sig = False, 0, None

    def close_part(px, frac):
        frac = min(frac, st_["rem"])
        if frac > 1e-12:
            st_["pnl"] += frac * (st_["pos"] * (px - st_["ep"]) / st_["ep"] - cost)
            st_["rem"] -= frac

    def finish():
        out.append(st_["pnl"])
        st_["pos"] = 0

    for i in range(len(df)):
        sq, late = nse and bm[i] >= 910, nse and bm[i] >= 900
        pos = st_["pos"]
        if pos and sq:
            close_part(o[i], st_["rem"]); finish()
        if pend_exit or pend_dir:
            if not sq:
                if pend_exit and st_["pos"]:
                    close_part(o[i], st_["rem"]); finish()
                if pend_dir and not st_["pos"]:
                    p = pend_dir
                    st_.update(pos=p, ep=o[i], rem=1.0, pnl=-cost)
                    sh, sl_, sa = sig
                    ref = (sl_ - 4 * sa) if p == 1 else (sh + 4 * sa)
                    R = abs(o[i] - ref)
                    stop_lv = [[(sl_ - k * sa) if p == 1 else (sh + k * sa), f] for k, f in stops]
                    tp_lv = [[o[i] + p * R * r, f] for r, f in tps]
            pend_exit, pend_dir = False, 0
        pos = st_["pos"]
        if pos:
            moved_be = False
            for lv in stop_lv:
                if lv[1] > 0 and ((pos == 1 and l[i] <= lv[0]) or (pos == -1 and h[i] >= lv[0])):
                    close_part(min(o[i], lv[0]) if pos == 1 else max(o[i], lv[0]), lv[1])
                    lv[1] = 0
            for j, lv in enumerate(tp_lv):
                if st_["rem"] > 1e-12 and lv[1] > 0 and ((pos == 1 and h[i] >= lv[0]) or (pos == -1 and l[i] <= lv[0])):
                    close_part(max(o[i], lv[0]) if pos == 1 else min(o[i], lv[0]), lv[1])
                    lv[1] = 0
                    moved_be = moved_be or (j == 0 and be_after_tp1)
            if st_["rem"] <= 1e-12:
                finish()
            elif moved_be:
                stop_lv = [[st_["ep"], st_["rem"]]]
        pos = st_["pos"]
        if bull[i]:
            pend_exit = pend_exit or pos == -1
            if pos != 1 and not late:
                pend_dir = 1
        if bear[i]:
            pend_exit = pend_exit or pos == 1
            if shorts and pos != -1 and not late:
                pend_dir = -1
        if pend_dir:
            sig = (h[i], l[i], a14[i])
    return out


T = 1 / 3
VARIANTS = [
    ("Baseline: exit on signal, 1 stop @4 ATR", dict()),
    ("1 TP @0.7R (all out)", dict(tps=((0.7, 1.0),))),
    ("3 TPs: 1/3 each @0.7 / 1.2 / 1.5R", dict(tps=((0.7, T), (1.2, T), (1.5, T)))),
    ("3 TPs + stop to breakeven after TP1", dict(tps=((0.7, T), (1.2, T), (1.5, T)), be_after_tp1=True)),
    ("1/2 @0.7R, rest rides to signal, + BE", dict(tps=((0.7, 0.5),), be_after_tp1=True)),
    ("1 stop @2 ATR", dict(stops=((2.0, 1.0),))),
    ("1 stop @1 ATR", dict(stops=((1.0, 1.0),))),
    ("2 SLs: 1/2 @1 ATR, 1/2 @4 ATR", dict(stops=((1.0, .5), (4.0, .5)))),
    ("3 SLs: 1/3 each @1 / 2 / 4 ATR", dict(stops=((1.0, T), (2.0, T), (4.0, T)))),
    ("Full ladder: 3 SLs + 3 TPs + BE", dict(stops=((1.0, T), (2.0, T), (4.0, T)),
                                          tps=((0.7, T), (1.2, T), (1.5, T)), be_after_tp1=True)),
]

if __name__ == "__main__":
    m5 = load_nse("5m")
    sets = [("5-MINUTE", m5, True, True, 0.0005),
            ("15-MINUTE", {t: resample_nse(d, "15min") for t, d in m5.items()}, True, True, 0.0005),
            ("DAILY long-only", load_nse("1d"), False, False, 0.0011)]
    for name, data, nse, shorts, cost in sets:
        print(f"\n{name}\n  {'variant':<40}{'gross':>7}{'net':>8}{'t':>7}{'win':>6}   (bp/trade)")
        for lab, kw in VARIANTS:
            g = sum((sim(d, cost=0.0, nse=nse, shorts=shorts, **kw) for d in data.values()), [])
            n = sum((sim(d, cost=cost, nse=nse, shorts=shorts, **kw) for d in data.values()), [])
            t = st.mean(n) / (st.stdev(n) / math.sqrt(len(n)))
            print(f"  {lab:<40}{st.mean(g)*1e4:>+7.2f}{st.mean(n)*1e4:>+8.2f}{t:>+7.2f}"
                  f"{sum(x > 0 for x in n) / len(n):>6.0%}")
