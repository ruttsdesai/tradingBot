# TOPG Trading Bot — Strategy Spec (DRAFT for review)

**Status:** draft, 26 Dec 2026. Extracted from the three TOPG course transcripts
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
   **Bot rule (proposed):** run the indicator's own CHOCH logic on 1-minute bars;
   enter on the first CHOCH in the trade direction while price is inside the zone.
   **[CONFIRM: is the 1m CHOCH alone enough, or must a candle pattern also appear?]**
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
- **Bot rule (proposed):** TP = nearest opposing level, capped at 100 pips for 15m
  levels; close 50% at +1R and move the stop to breakeven.
  **[CONFIRM which management variant]**

## 7. When to trade

- **Sessions:** London and New York. **No trading in the Asian session**
  (*2026u, 23:26*). Examples: 12:30 IST (London), 7:00–8:00 PM IST (New York).
  **[CONFIRM exact hours, in Eastern time for Rutt]**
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
