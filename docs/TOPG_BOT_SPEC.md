# TOPG Trading Bot — Strategy Spec (DRAFT for review)

**Status:** rules agreed 26 Dec 2026 (sections 4, 6, 7 decided by Rutt; see *Decisions*). Originally drafted 26 Dec 2026. Extracted from the three TOPG course transcripts
(`TOPG_Course_2025`, `TOPG_2026`, `TOPG_2026_updated`) and the RM's Jadu Tona
indicator (`tradingview/rm_jadu_tona.pine`). **Nothing here is approved yet.**
Rules marked **[CONFIRM]** are my reading of a discretionary judgement and need
Rutt's sign-off before any code is written against them.

Citations are *course file, video timestamp* so each rule can be checked.

---

## 1. Market and units

- **Instrument:** XAUUSD (gold), the course's main market (278 mentions vs ~50 for
  EURUSD and ~30 for GBPUSD).
- **Pip convention (MT5):** 1 pip = **$0.10** of gold price. The course's own
  example: 0.10 lot with a 25-pip stop = $25 risk (*2025, risk-free section*).
  So a 20-pip stop is a **$2.00** move in gold.

## 2. Levels (where to trade) — from the indicator

The indicator marks zones from candle **wicks**; the bot uses the same logic,
ported to Python and checked against TradingView.

| Level | Meaning | Course rating |
|---|---|---|
| **TJL 1 / TJL 2** | Trend Joining Levels: the broken swing / the pullback swing at a Break of Structure | TJL 2 = **A+** ("last support in the market") |
| **QML** | Quasimodo level: the last TJL 1 when the trend flips (CHOCH) | **A+** |
| **D-CHOCH QML** | QML after a dual change of character | **A+** |
| **ISS 4** | Internal Structure Shift, 4th level | **A+** |
| SBR / RBS | Support Becomes Resistance / Resistance Becomes Support (at a CHOCH) | A+ in some examples **[CONFIRM]** |
| DT / DB | Double top / double bottom | traded **[CONFIRM]** |

- A level is used **once**: it is spent when price touches it (the indicator's
  "Stop on tap").
- "If the market is very trending, trade from TJL 1" (*2025, 37:13*), because
  price may not pull back as far as TJL 2. **[CONFIRM: how does the bot define
  "very trending"?]**

## 3. Timeframes

| Role | Timeframe | Source |
|---|---|---|
| Weekly map (bias, big zones) | 4H and Daily, marked **on Monday** | *2025, 39:34* |
| Daily trading levels | **1H** (directional, 100+ pips) and **15m** (scalps) | *2025, 39:42* |
| Entry confirmation | **1-minute** | *2025, 34:33 & 38:27* |
| At a 4H/Daily zone | wait for a **1H CHOCH** | *2025, ~40:30* |

## 4. Entry

Price must **tap** the zone (the course is explicit: "without a tap, how will it
play?" *2026u, 1:00:04*). Then one of:

1. **1-minute confirmation (default).** A 1-minute change of character (CHOCH)
   in the trade's direction while price is in the zone. The course also accepts a
   5-wave CHOCH (enter at levels 3–4 instead of waiting for the full CHOCH) and
   candle patterns (morning star + bullish engulfing) (*2025, 34:38–37:38*).
   **DECIDED:** the indicator's own CHOCH logic, run on 1-minute bars, is the whole
   trigger. No candle pattern is required (the course treats patterns as
   alternatives, not add-ons, and "morning star" has no single coded definition).
2. **Direct entry (no confirmation)** only if **all** hold (*2026u, ~59:00–1:03:00*):
   - the level is **A+**;
   - the zone is small enough for a **20–30 pip** stop (an M15 A+ zone of ~20 pips is the example);
   - the account is **already profitable that day**;
   - the market is **not volatile**: no recent 100–200 pip candles.
   **Bot rule (proposed):** direct entries OFF in version 1 (simplest, most testable).

## 5. Stop-loss

- Beyond the zone (below a buy zone / above a sell zone) **plus 5–7 pips** for
  spread and breathing room (*2025, 36:16*).
- **Maximum 20–25 pips; the strategy never takes more than 25–30** (*2025, 35:26 & 36:32*).
  "A big stop-loss trade is always a losing trade" (*2025, end of class*).
- If the stop would be larger: **wait for price to go deeper into the zone** and
  confirm there (*2025, 35:53*); otherwise skip.
- **Bot rule (proposed):** stop = zone edge ± 6 pips; skip the trade if the stop
  from the entry price would exceed **25 pips**.

## 6. Take-profit and trade management

- **Target:** the next area where price previously reversed, on the level's
  timeframe (the "ultimate TP") (*2025, 37:43–38:53*).
- **Expectations:** 15m scalp 50–80 pips, max 100; 1H directional 100+ (*2025, ~40:00*).
- **Risk-free management** (*2025, risk-free section*): at **+1R** (profit = stop
  distance), close **50%** and the rest can no longer lose. Alternative given:
  at +50 pips book 70%, at +80 book 90%, leave 10% with stop at breakeven.
- **DECIDED — the course's own "risk-free" method:** close **50% at +1R** and
  **leave the stop where it is** (worst case afterwards is breakeven overall; a
  stop moved to entry gets knocked out by normal 1-minute noise). The other half
  runs to the target: the nearest opposing level, capped at 100 pips for 15m
  levels and 200 pips for 1H levels.

## 7. When to trade

- **Sessions:** London and New York. **No trading in the Asian session**
  (*2026u, 23:26*). Examples: 12:30 IST (London), 7:00–8:00 PM IST (New York).
- **DECIDED — new entries only in:** **07:00–11:00 London time** (2:00–6:00 AM
  Eastern) and **08:00–11:30 New York time**. Defined by each city's clock so
  daylight saving is handled automatically. **Everything closed by 4:30 PM New
  York time**, before the 5 PM daily break when spreads widen and overnight fees apply.
- **News:** avoid; "news trading is gambling" (*2026u, ~4200*).
  **Bot rule (proposed):** no new entries from 15 min before to 15 min after
  high-impact USD news.
- **Calendar quarters:** the course says the strategy plays best in Q2 and Q3
  (*2026u*). Recorded only — not a bot rule.

## 8. Risk per trade

- The course's examples use **5% risk per trade** (*2025, ~1440*). That is far too
  high for an automated system: five losses in a row (normal) costs ~23%.
- **Bot rule (proposed): 0.5% per trade, max 2 trades open, stop trading for the
  day after 2 losses** (the course: "two stop-losses gone, then leave it", *2025, ~6870*).

## Decisions (26 Dec 2026)

| Question | Decision | Why |
|---|---|---|
| Entry trigger | 1-minute CHOCH alone | The course's main method; exactly codeable from the indicator |
| Trading hours | London 07:00–11:00, New York 08:00–11:30 (local clocks); flat by 16:30 NY | Matches the course's session examples; avoids Asia and the daily rollover |
| Profit-taking | 50% at +1R, stop unchanged, rest to target | The course's own method; scales with each trade's stop |
| Which levels (v1) | **A+ only:** TJL 2, QML, ISS 4, D-CHOCH QML | The course's best-rated levels; TJL 1 needs "very trending", which has no definition |
| D-CHOCH direction | The **new** CHOCH's direction | Course, *2026u, ~6008*: after a dual CHOCH the earlier levels "convert to the buying side" |
| 4H / Daily zones | Not in v1 | Adds a second confirmation model (1H CHOCH); can be added once v1 is tested |
| Direct entries | Off in v1 | Needs "already profitable today" and "not volatile", both judgement calls |

## 9. What a bot cannot copy

The instructor's trades include judgement no rule captures: "my bias", "this
price point has no juice left", "can I afford this stop?". A bot replaces those
with fixed rules, so **its results will differ from the instructor's** — and the
backtest measures the rules, not the instructor.

---

## Build plan (gates — each must pass before the next starts)

| Stage | What | Gate to pass |
|---|---|---|
| 1 | Port the indicator to Python; check its levels match TradingView on the same chart | Levels match on ≥ 95% of a sample week |
| 2 | Backtest this spec on 5 years of XAUUSD (1-minute data) | Pre-registered rules, written before results (like `docs/GOLD_TEST_PLAN.md`) |
| 3 | Bot on a **broker practice (demo) account**, live prices, fake money | 6–8 weeks / ≥ 30 trades, results within the backtest's range |
| 4 | Real money, minimum size | Real fills match the model |

**Broker (to decide):** the bot needs an API. The leading candidate is **OANDA**:
Rutt already charts on OANDA, and a free practice account gives both an order API
and years of 1-minute gold history (solving the data problem from the gold
test). Checked 26 Dec 2026: OANDA (Canada) Corporation ULC offers XAU/USD CFDs
to Canadian clients, is CIRO-regulated and CIPF-covered, and trades Sunday 5 pm –
Friday 5 pm New York time. **Still to confirm at sign-up:** that a Canadian
practice account includes API (v20) access. Alternative: MetaTrader 5's Python
API (Windows only, runs on Rutt's laptop).

---

## Stage 2 test plan — PRE-REGISTERED 26 Dec 2026, before any TOPG backtest was run

Do not edit after results arrive. Corrections go below the original, dated.

**Data:** XAUUSD, about 5 years, 1-minute bars (OANDA practice-API candles with
real bid/ask if available; otherwise Dukascopy bid + modelled spread). 15m and 1H
bars are built from the 1-minute data. Because every rule above came from the
course rather than from fitting the data, **the whole period counts as a test**.

**Exact mechanics (so the test has no room for interpretation):**
1. *Levels:* the Python port of the indicator, run on 15m and on 1H bars. A level
   exists from the close of the bar that created it. A+ kinds only.
2. *Arm:* the first 1-minute bar whose range touches an active level's zone,
   inside a trading window.
3. *Expire* the setup on the first of: a 1-minute close beyond the zone's far edge;
   120 minutes after arming; the trading window closing.
4. *Trigger:* a 1-minute CHOCH (indicator logic on 1m bars) in the level's
   direction while armed. Enter at the **next 1-minute open**.
5. *Stop:* zone far edge ∓ 6 pips ($0.60). If entry-to-stop exceeds **25 pips
   ($2.50)**, skip this trigger but stay armed (the course: wait deeper).
6. *Target:* nearest opposing A+ level on the same timeframe (its near edge),
   capped at 100 pips (15m) / 200 pips (1H). If the target is closer than +1R,
   skip the trade.
7. *Management:* 50% closed at +1R; stop unchanged; remainder to target, stop, or
   16:30 New York, whichever comes first. Stop is checked before target within a
   bar (conservative); gaps fill at the open.
8. *News proxy:* no entries 08:15–08:45 New York time (the slot of most major US
   releases: CPI, jobs, GDP, retail sales).
9. *Risk:* 0.5% of equity per trade, max 2 open trades, no new trades after 2
   losses in a day.
10. *Costs:* real bid/ask where available, else a 3.5-pip ($0.35) spread, plus 1 pip
    slippage on stop exits. Stress test at **double** costs.

**PASS requires ALL of:**
1. **At least 100 closed trades** (fewer → inconclusive, which counts as not passing).
2. **Average result per trade > 0 with t > 2**, measured in R, at base costs.
3. **Still positive at double costs.**
4. **Positive in both halves** of the period (split at the middle date).
5. **Maximum drawdown ≤ 15%** at 0.5% risk per trade.

**Any miss → STOP.** No tuning of the rules to rescue a failed test; that is how a
backtest ends up flattering itself. A pass moves to Stage 3 (demo account).
Results are also reported by level type, timeframe and session, for information
only — not as a way to pick the best slice after the fact.

**Clarifications, 26 Dec 2026 — added while building the backtester, before any
result on real data existed** (mechanics only; no pass rule changed):
- Rule 2: if a level's *first* touch happens outside the trading windows, the
  level is spent and not traded (TradingView deactivates it on that touch).
- Rule 6: a trigger whose target is closer than +1R is skipped but the setup
  stays armed, the same as a too-wide stop (rule 5).
- Rule 3: the 120-minute expiry counts clock minutes, not candles.
- Expected risk, noted before seeing real data: in synthetic gold-like
  volatility the 25-pip ($2.50) stop cap skipped every trigger, and most zones
  were first touched outside the windows. The real test may therefore produce
  fewer than 100 trades, which the plan already defines as inconclusive.

---

## Stage 1 RESULT — 26 Dec 2026: PASSED

The Python port (`lab/topg/structure.py`) was run on the last 500 five-minute
XAUUSD candles to the Christmas Eve close (23–24 Dec 2026, Dukascopy data),
matching the indicator's `calc_bars_count=500`. Its zone list
(`lab/topg/compare_levels.py --tf 5min`) was compared by Rutt against the RM's
Jadu Tona indicator on TradingView (OANDA:XAUUSD, 5m): **zones match**. Also
hand-traced on a constructed price path, and run on 100,000 synthetic candles
with no invalid zones. Next: Stage 2, which needs ~5 years of 1-minute data.

---

## Stage 2 RESULT — 26 Dec 2026: **FAILED → stop (per the pre-registered rule)**

Data: OANDA practice API, XAU_USD 1-minute **real bid/ask**, 01 Dec 2021 → 24 Dec
2026 (1,790,751 candles; median spread $0.37). Run: `lab/topg/run_stage2.py`.
Rules above were not edited.

| Criterion | Result | |
|---|---|---|
| 1. ≥ 100 trades | **7 trades** | FAIL |
| 2. Avg R > 0, t > 2 | −0.39 R/trade, t −1.07 | FAIL |
| 3. Positive at 2× costs | −0.75 R/trade (6 trades) | FAIL |
| 4. Positive in both halves | −0.39 R before Jun 2024 (7 trades); **no trades after** | FAIL |
| 5. Max DD ≤ 15% | −2.1% | pass (trivially) |

Funnel: 4,464 A+ zones → 1,843 first touched outside the trading windows →
2,193 armed → 448 one-minute CHOCH triggers → **387 skipped because the stop would
exceed 25 pips** → 54 blocked (hours/news/limits) → 7 trades.

**Why so few trades (diagnosis from zone sizes, not from profit):** the course's
stop limit is fixed in pips, but gold's moves grew ~7× over the period:

| Year | Gold (median) | 1-min range | A+ zone height 15m / 1H | Zones whose stop could fit 25 pips |
|---|---|---|---|---|
| 2021–23 | ~$1,800–1,950 | $0.28–0.42 | $0.5–0.8 / $1.6–2.1 | 77–89% |
| 2024 | $2,381 | $0.55 | $1.15 / $2.20 | 67% |
| 2025 | $3,345 | $1.07 | $2.18 / $4.05 | 37% |
| 2026 | $4,378 | $1.96 | $3.81 / $7.86 | 19% |

And even where a zone is small, a 1-minute CHOCH confirms only after price has
bounced away from the zone's far edge, so the stop from the entry is usually wider
than the zone itself. **Taken literally — 1-minute confirmation, stop beyond the
zone, 25-pip maximum — the rules almost never allow a trade on today's gold.** The
instructor's live trades rely on judgement these rules cannot capture. Any change
(e.g. a stop scaled to volatility, or placed beyond the 1-minute swing) is a **new
strategy**, needing its own pre-registration — not a rescue of this one.

---

## Version 2 ("looser") — PRE-REGISTERED 26 Dec 2026, before any v2 code or result

Rutt chose to test one looser version after v1 failed. **Exactly two changes**
from v1; everything else (levels, arming, 1-minute CHOCH trigger, expiry, sessions,
news, management, risk, costs, pass criteria) is identical.

1. **Stop placement — beyond the 1-minute swing, not the whole zone.** For a buy,
   the stop goes below the lowest 1-minute low from arming to the CHOCH candle
   (inclusive), minus the pad; for a sell, above the highest high plus the pad.
   *Why:* the course's own example, "1-minute CHOCH in this zone, only a 20-pip
   stop" (*2025, ~6085*), is only possible with a stop on the 1-minute structure.
2. **Course pip amounts scale with gold's volatility.** Every pip number in the
   rules (6-pip pad, 25-pip stop cap, 100/200-pip target caps) is multiplied by
   `f = max(1, ATR / $1.00)`, where ATR is the 14-candle average true range of
   1-minute bid candles at the trigger. *Why:* the course was taught in 2025–26,
   when gold's typical 1-minute range was about $1 (2025 median: $1.07), so its pip
   numbers assume that; they are never made *tighter* than the course's own.
   `$1.00` is a round anchor from that year, not a fitted value.

**Pass criteria:** the same five as v1, at base and double costs.

**What a pass would and would not mean:** the 2021–26 data has already been looked
at (v1's funnel and its 7 trades), so this backtest cannot be fully independent.
A pass authorises only **Stage 3 on the OANDA demo account (6–8 weeks, ≥ 30
trades)**, which becomes the real test. **A fail ends the TOPG bot project** — no
version 3 on this data.

## Version 2 RESULT — 26 Dec 2026: **FAILED → the TOPG bot project ends here**

Same data and runner (`run_stage2.py --version 2`), rules exactly as pre-registered.

| Criterion | v1 | **v2** | |
|---|---|---|---|
| 1. ≥ 100 trades | 7 | **16** | FAIL |
| 2. Avg R > 0, t > 2 | −0.39 R, t −1.07 | **−0.60 R, t −2.84** | FAIL |
| 3. Positive at 2× costs | −0.75 R | **−0.65 R** | FAIL |
| 4. Both halves positive | −0.39 / none | **−0.57 / −1.04 (1 trade)** | FAIL |
| 5. Max DD ≤ 15% | −2.1% | −4.7% | pass |

v2 exits: 11 full stops, 4 stopped after banking half at +1R (≈ breakeven), 1 target.
Win rate 6%. Funnel: 445 one-minute CHOCH triggers, **375 still skipped** because even
the 1-minute-swing stop exceeded the volatility-scaled cap.

**Conclusion.** Two independent problems, now both visible:
1. **The setup the course describes rarely exists on gold.** A 1-minute CHOCH by
   definition travels well past the low it started from, so a stop beyond that swing
   is usually several ATR away — far more than the course's "20–25 pips", even
   scaled for volatility. The instructor's tight-stop entries are the exception, and
   picking those out is the judgement a rule cannot copy.
2. **When the rules do allow a trade, it mostly loses**: 15 of 16 v2 trades were
   stopped out (11 at a full loss), and v2's per-trade result is negative with
   t −2.84. Combined with v1, 23 mechanical TOPG trades in five years, net clearly
   negative.

Per the pre-registered rule, there is no version 3 on this data. The Python engine,
backtester and OANDA data remain for testing any *new* idea the same way.

---

## Version 3 ("follow every signal") — EXPLORATORY, recorded 26 Dec 2026 before running

After v2 failed, Rutt chose to override the stop rule above and test the plainest
possible version: *"whenever he says buy, we buy; whenever he says sell, we sell;
risk:reward 1:2."* Rules, fixed before any v3 result:

1. **Signals:** every zone the indicator draws on the 15m and 1H charts with a BUY or
   SELL label — all kinds (TJL1, TJL2, QML, SBR/RBS, DT/DB, ISS, dual-CHOCH), not only A+.
2. **Entry:** a limit order at the zone's near edge while the zone is live — buy at the
   top of a BUY zone (filled at the ask), sell at the bottom of a SELL zone (at the bid);
   a gap through the edge fills at the open. Each zone trades at most once.
3. **Stop:** beyond the zone's far edge + 6 pips ($0.60). **Target:** 2 × the risk.
4. **Nothing else:** no sessions, news filter, 1-minute CHOCH, stop cap, expiry, limit
   on open trades or daily losses. Trades stay open until stop or target.
5. If the stop and target are both inside one candle, it counts as a stop (conservative);
   the target is not checked on the entry candle.
6. Costs: real bid/ask, +$0.10 slippage on stops; stress = spread ×2, slippage ×2.
   Breakeven win rate at 1:2 is 33.3% before costs.

Scored on the same five criteria (drawdown with every trade at 0.5% risk, overlaps allowed).
**Status: exploratory.** This data has now been looked at twice, so a good result
could still be luck from trying several versions; it would justify **demo trading
only**, never real money on the backtest alone.

## Version 3 RESULT — 26 Dec 2026: **FAILED**

`lab/topg/follow_signals.py`, 5 years of OANDA real bid/ask. 11,422 zones → 9,317 trades.

| | Trades | Avg R/trade | Win rate | Max drawdown at 0.5% risk |
|---|---|---|---|---|
| Base costs | 9,317 | **−0.33** (t −9.9) | 25.2% | account wiped out |
| Double costs | 8,611 | −0.55 | 19.1% | wiped out |
| *Zero costs (diagnostic)* | 10,260 | **−0.03** (t −2.2) | **32.4%** | −87% |

Every year, every timeframe and almost every zone type lost at real costs. (The
drawdown shows past −100% because ISS 3 zones are often a few cents tall: a gap
through such a tight stop loses many R at once.)

**The key finding is the zero-cost line.** At 1:2, a coin flip wins 33.3%. The zones
win 32.4% even before any cost — **no better than random entries.** Price bounces off
an indicator zone about as often as it would off any price, so there is nothing for
costs to eat into; spreads (~$0.37 against a median $2.19 risk, ≈ 0.17 R per trade)
turn "no edge" into a steady loss. The best zone types at zero cost (QML +0.06 R,
SBR +0.02 R) are within noise of zero.

Conclusion across v1–v3: the indicator's zones have no measurable predictive value on
gold 2021–26, whether filtered strictly (v1, v2) or taken in full (v3).
