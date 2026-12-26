# Trading Bot — Complete Project Guide

**Owner:** Rutt Desai · **Repository:** `ruttsdesai/tradingBot` · **Branch:** `claude/continued-session-4tt3yo`
**Written:** 27 Nov 2026 · Covers the project from its first commit (30 May 2026) to today.

This document explains what was built, how to run it, what every folder and file
does, what was tested, and what the tests found. It is written to be read on its
own, by you or by anyone you hand the project to.

---

## Contents

1. [The project in one page](#1-the-project-in-one-page)
2. [Timeline](#2-timeline)
3. [How the code is organised](#3-how-the-code-is-organised)
4. [Running it](#4-running-it)
5. [The live/paper trading bot (Dhan, NSE)](#5-the-livepaper-trading-bot-dhan-nse)
6. [Strategies](#6-strategies)
7. [Risk management and costs](#7-risk-management-and-costs)
8. [The research lab](#8-the-research-lab)
9. [TradingView indicators](#9-tradingview-indicators)
10. [What the testing found](#10-what-the-testing-found)
11. [Bugs found and fixed](#11-bugs-found-and-fixed)
12. [Security and credentials](#12-security-and-credentials)
13. [Current status and next steps](#13-current-status-and-next-steps)
14. [File index](#14-file-index)

---

## 1. The project in one page

**What it is.** A Python algorithmic trading system that can backtest, paper-trade
and live-trade several technical strategies across Indian stocks (NSE, through the
Dhan broker), US/Canadian stocks (Interactive Brokers, Alpaca), and crypto
(Binance). Around it sits a research **lab** for testing ideas before they touch the
bot, and a set of **TradingView Pine scripts** for manual trading on charts.

**Main pieces**

| Piece | What it does |
|---|---|
| `cli.py` | One command-line entry point for everything (`python cli.py <command>`) |
| `engine/` | Trading engines (paper, Dhan, IBKR, crypto), portfolio, risk manager, notifications |
| `strategies/` | Five technical strategies plus an ensemble voter |
| `backtest/` | Daily and intraday backtesters |
| `lab/` | Research experiments, each with its prediction written down before it ran |
| `tradingview/` | Pine scripts for charts: the bot's signals, a crypto version, and a cleaned third-party indicator (EzAlgo) |
| `docs/` | This guide, the command reference, the test plans and the running project notes |

**What was learned — the honest headline.** The engineering works: the bot ran
reliably for weeks (97–100% of market minutes polled, no missed square-offs). The
*strategies* do not make money after costs. Across NSE intraday, NSE daily,
cross-sectional, and five years of gold, every idea either failed outright or found
a real but small edge that **trading costs ate several times over**. That finding is
consistent across independent datasets, so it is the most reliable result in the
project. Details are in [section 10](#10-what-the-testing-found).

---

## 2. Timeline

| When | What happened |
|---|---|
| 30 May 2026 | Initial multi-strategy bot: 5 strategies, US/India/crypto backtests, Binance testnet |
| Jun 2026 | Walk-forward testing, grid search, charts, scheduler, IBKR and Dhan live engines |
| 2 Jul | "Day trading bot with parallel strategies" session; intraday backtester |
| Jul | Dhan paper trading goes daily. Fixed: false −34% daily-loss lockout (cash never updated on fills). Added consensus voting, session logging, Telegram notifications, re-entry cooldown, QuickEdit fix |
| 25–26 Jul | **Strategy lab** built. Swing, regime, long/short and signal-power tests all fail. Found the backtester charged costs on buys only, so every earlier backtest was optimistic |
| 3–7 Aug | Trailing-stop-only exit tested live: −₹1,166 in 5 days (t = −2.62). Reverted |
| 7 Aug | **Pre-registered 2-week test** of the reverted config, decision rule agreed in advance |
| 21 Aug | Test concluded: **t = +0.46 → inconclusive → stop** (per the agreed rule). Consensus-threshold lab test rejected. Sizer bug fixed |
| 22 Aug | **Cross-sectional lab**: first real effect found (1-day sector reversal, +6.8 bp/day, t = 3.8), but one-third the size of its costs |
| Oct | TradingView: EzAlgo third-party indicator reviewed, backtested (no edge), cleaned and rebuilt. Exit alerts, live TP/SL, "My trade" mode, accuracy tracker |
| 7 Oct | **Gold test**: plan pre-registered, 5 years of spot XAUUSD backtested — **fails every rule** |
| Oct–Nov | Paper trading EzAlgo on XAUUSD (user, TradingView, Canada) |
| 27 Nov | This guide. Lost EzAlgo/gold lab scripts recreated into `lab/` |

---

## 3. How the code is organised

```
tradingBot/
├── cli.py                    Command-line entry point (all commands)
├── config.yaml               All settings: tickers, strategies, risk, costs
├── scheduler.py              Runs strategies on a daily/continuous schedule
├── requirements.txt          Python dependencies
├── .env.example              Template for API keys (copy to .env — never commit .env)
├── start_paper_bot.bat       Windows: double-click to start a day of Dhan paper trading
├── check_paper_status.bat    Windows: print the paper account's status
│
├── engine/                   Trading engines and shared machinery
│   ├── dhan_live_trader.py   The main bot: Dhan/NSE intraday, paper or live (1,600 lines)
│   ├── dhan_paper_trader.py  Simulated Dhan broker with realistic costs
│   ├── paper_trader.py       Generic paper trading + the backtest fill model
│   ├── ibkr_live_trader.py   Interactive Brokers (US/Canada/India via IBKR)
│   ├── crypto_live_trader.py Binance (testnet or live)
│   ├── live_trader.py        Alpaca (US stocks)
│   ├── portfolio.py          Positions, cash, trades, P&L, drawdown
│   ├── risk_manager.py       Position limits, allocation caps, stops, daily-loss limit
│   ├── notifier.py           Telegram notifications (bot token or user account)
│   ├── rebalancer.py         Portfolio rebalancing
│   ├── walk_forward.py       Walk-forward optimisation
│   └── charts.py             Backtest charts
│
├── strategies/               Signal generators (each returns BUY / SELL / HOLD per bar)
│   ├── base.py               Strategy interface
│   ├── rsi_mean_revert.py    RSI(14): buy < 30, sell > 70
│   ├── bollinger_bands.py    Bollinger Bands (config: 10-period, 1.5 std)
│   ├── ma_crossover.py       20/50 moving-average crossover
│   ├── macd.py               MACD 12/26/9
│   ├── momentum_breakout.py  20-bar breakout
│   ├── ensemble.py           Votes across strategies
│   └── parallel_day_trade.py Intraday multi-strategy day trader
│
├── backtest/
│   ├── runner.py             Daily-bar backtester
│   └── intraday_runner.py    Intraday backtester with the bot's session rules
│
├── data/
│   ├── stocks.py             Yahoo Finance download (daily + intraday)
│   ├── crypto.py             Crypto data
│   └── dhan_securities.csv   NSE symbol → Dhan security-ID map
│
├── lab/                      Research experiments (never change the live bot)
│   ├── README.md             What each experiment tested and found
│   ├── run_experiment.py     Exit/trailing-stop variants on the live strategies
│   ├── run_swing.py          Swing trading vs buy-and-hold
│   ├── run_regime.py         Bull/bear regime filters
│   ├── run_signals.py        Do trend/momentum/volatility signals predict anything?
│   ├── run_volume.py         Volume signals
│   ├── run_mtf.py            Multi-timeframe confirmation
│   ├── run_consensus.py      Does requiring 2-of-3 strategy agreement help?
│   ├── run_xsectional.py     Cross-sectional (sector-relative) mean reversion
│   ├── ezalgo/               EzAlgo indicator tests on NSE (review, walk-forward, exit ladders)
│   └── gold/                 Spot XAUUSD data fetcher + the 5-year Stage 1 test
│
├── scripts/                  One-off utilities (position check, ranking, monthly trades)
│
├── tradingview/              Pine Script v6 indicators for TradingView
│   ├── README.md             How to install and read each one
│   ├── dhan_bot_signals.pine The bot's exact NSE signals on a chart
│   ├── crypto_bot_signals.pine Crypto version (4H/daily, rescaled)
│   └── ezalgo_cleaned.pine   Cleaned EzAlgo with trade tracking and accuracy panel
│
└── docs/
    ├── PROJECT_GUIDE.md      This document
    ├── README.md             Original project readme
    ├── COMMANDS.md           Full command reference
    ├── CHAT_MEMORY.md        Running project notes / handoff log (most detailed history)
    ├── GOLD_TEST_PLAN.md     Pre-registered gold test plan + its result
    └── paper_trade_log.csv   Template for logging manual paper trades
```

**Not in the repository (by design):** `.env` (your keys), `state/` (live paper
account), `logs/` (session logs), and `data/*_cache/` (downloaded price data —
re-fetched automatically).

---

## 4. Running it

### Setup (once)

```bash
pip install -r requirements.txt
cp .env.example .env        # then fill in only the keys you need
```

Paper trading needs **no API keys**. Live trading needs the broker's keys in `.env`.

### Daily Dhan paper trading (Windows)

Double-click **`start_paper_bot.bat`**. It pulls the latest code, starts the bot
with ₹1,00,000 of virtual capital on the paper basket, and saves everything to
`logs/paper_<date>.log`. Leave the window open all day; stop with Ctrl+C. Check
progress with **`check_paper_status.bat`**.

### Most-used commands

| Command | What it does |
|---|---|
| `python cli.py dhan-live --paper --capital 100000` | Dhan paper trading (what the .bat runs) |
| `python cli.py paper-status` | Paper account summary |
| `python cli.py backtest --india` | Daily backtest of all strategies on NSE |
| `python cli.py backtest-intraday -t KOTAKBANK.NS` | Intraday backtest |
| `python cli.py walk-forward -t TCS.NS` | Walk-forward optimisation |
| `python cli.py grid-search -t TCS.NS` | Parameter grid search |
| `python cli.py chart -t TCS.NS` | Chart a backtest |
| `python cli.py telegram-setup` | One-time Telegram login for notifications |
| `python cli.py fill-quality` | Slippage report from live fills |
| `python lab/<experiment>.py` | Run a lab experiment |

The full list is in `docs/COMMANDS.md`.

---

## 5. The live/paper trading bot (Dhan, NSE)

`engine/dhan_live_trader.py`, driven by `python cli.py dhan-live`.

**Each 60-second cycle during market hours (09:15–15:30 IST):**

1. Fetch 5-minute bars for each ticker.
2. Ask each strategy for a vote: BUY, SELL or HOLD.
3. **Consensus rule:** act if BUY votes outnumber SELL votes (or the reverse). A tie
   or all-HOLD does nothing; HOLD abstains rather than vetoes.
4. Apply the gates: no new buys after 15:00, skip dead markets (ATR/close < 0.15%),
   15-minute re-entry cooldown after an exit, max 6 positions, max 16% per position.
5. Manage exits: strategy SELL signals, a 120-minute time-exit for stale positions,
   and a forced square-off of everything at 15:10.
6. Record fills, update cash and P&L, send Telegram notifications, and write the
   day's `[SUMMARY]` line at 15:30.

**Paper basket (as run):** ASIANPAINT, BAJFINANCE, M&M, SUNPHARMA, KOTAKBANK with
RSI mean reversion, Bollinger Bands and MA crossover.

**Reliability features added during the project:** cash synced on every fill
(fixed a false daily-loss lockout), timing checks before and after each data fetch,
Windows QuickEdit disabled (clicking the console used to freeze the bot), full
session logging, a startup banner that prints the *actual* risk settings in use,
and `state/fill_quality.csv` for measuring slippage once live.

---

## 6. Strategies

| Strategy | Rule (as configured) | Notes |
|---|---|---|
| RSI mean reversion | Buy when RSI(14) < 30, sell when > 70 | Buys weakness |
| Bollinger Bands | Buy below lower band, sell above upper (10-period, 1.5 std) | Drives ~70% of live entries |
| MA crossover | Buy when SMA(20) crosses above SMA(50); sell on the reverse | Fires only on the cross bar |
| MACD | 12/26/9 signal-line cross | Used in daily backtests/scheduler |
| Momentum breakout | Close above the 20-bar high | Best performer on ETH in the crypto test |
| Ensemble | Vote across strategies | Superseded by the consensus rule in the live bot |

---

## 7. Risk management and costs

**Risk manager** (`engine/risk_manager.py`): max positions, max allocation per
position, stop-loss and take-profit, optional trailing stop (percentage or ATR),
and a daily-loss limit that blocks new buys.

**Costs are the single most important number in this project.** Dhan intraday
costs about **0.05% per side (≈0.1% round trip)** at ₹15,000 positions: brokerage
`min(₹20, 0.03%)` per order, plus STT, exchange fees, GST and stamp duty. Because
brokerage **caps at ₹20 above ₹66,667 per order**, the round-trip cost falls to
about 0.059% at ₹2,00,000 positions. Every backtest and the paper simulator charge
costs on **both** buys and sells. (Early versions charged only buys, which made all
results look better than they were — see section 11.)

---

## 8. The research lab

`lab/` exists so ideas are tested **before** they touch the bot. Its rules:

- **Write the prediction down before running.** Every experiment's docstring
  records what it was expected to show, so results cannot be reinterpreted later.
- **Charge realistic costs**, and re-run at double costs.
- **Use t-statistics**, not totals. A result needs roughly |t| > 2 to mean anything,
  and a higher bar when many settings were tried.
- **Split-sample check.** A real effect shows up in both halves of the data.
- **Controls.** For example, the cross-sectional test runs the exact opposite
  strategy as a control: the two must mirror each other, or the harness is broken.
- **The lab never edits `config.yaml`.** Promoting an idea is a separate, deliberate step.

Each experiment, with its result, is listed in `lab/README.md` and summarised in
the next section.

---

## 9. TradingView indicators

All in `tradingview/`, Pine Script v6. Paste into TradingView's Pine Editor, Save,
Add to chart. Install notes are in `tradingview/README.md`.

| Script | Use |
|---|---|
| `dhan_bot_signals.pine` | Shows exactly what the Dhan bot would do on a 5m NSE chart: vote table, consensus, gates, BUY/SELL labels, live ACTION panel |
| `crypto_bot_signals.pine` | Crypto version for 4H/daily, with rescaled volatility filter and trailing stop |
| `ezalgo_cleaned.pine` | A rebuilt version of the free "EzAlgo" indicator (see below) |

**`ezalgo_cleaned.pine` — what was changed from the original:**

- **No repainting:** Buy/Sell only appear on closed candles. A faint triangle warns
  while a signal is still forming.
- **Every exit shown with its net P&L**, losses included (the original only marked wins).
- **Stats panel** (bottom right): ACTION box, closed trades, win rate, average net
  per trade, profit factor — all after a cost you set (use **0.01%** for gold).
- **Signal accuracy panel** (bottom left): how often signals were right, Buy vs
  Sell, average move when right/wrong and how far each had peaked.
- **Live TP/SL levels** from the moment a trade fills, and live stop/target alerts.
- **"My trade" mode:** indicators cannot see your orders, so you enter your position
  and entry price in Settings; the ACTION box, levels and alerts then follow *your* trade.
- **NSE session rules** (no entries after 15:00, flat at 15:10 IST) now apply only to
  NSE/BSE symbols. They were previously active on gold by mistake.
- Fixed: lines anchored to the wrong candle, a "Show bands" toggle that did nothing,
  S&R zones creating 8 lines per candle, misleading input names, and a variable-name
  clash that stopped it compiling.

---

## 10. What the testing found

All results are **after costs** unless marked gross. "t" is the t-statistic:
|t| > 2 is the usual bar for "probably not luck".

### The bot's own strategies (NSE)

| Test | Result |
|---|---|
| Intraday backtest, 57 days, 5 tickers | ~+2%/yr net — tiny, and below buy-and-hold |
| Swing trading (daily) | **−11.1 percentage points/yr** vs buy-and-hold |
| Regime filters (bull/bear switching) | Risk-adjusted wash |
| Long/short regime switching | **−4.1%/yr**, −79% drawdown |
| Signal predictive power (trend, momentum, volatility, volume) | **Nothing cleared \|t\| ≥ 2** |
| Trailing stop replacing strategy sells | Won in the lab (+1.33% vs +0.41%), **failed live**: −₹1,166 in 5 days, t = −2.62 |
| **Pre-registered paper test** (reverted config, 12 days) | +₹28/day, **t = +0.46 → inconclusive → stop** |
| Requiring 2-of-3 strategy agreement | Worse: +₹12.66 → +₹0.24 per round trip |

**The key diagnostic from the paper test:** 242 trades, gross **+₹441**, costs
**−₹1,797**, net **−₹1,356**. The signal found a little real movement; costs were
about four times larger.

### Cross-sectional mean reversion (38 NSE large caps, 8 sectors)

Buy the sector laggard, short the leader, hold one day. **Gross +6.8 bp/day,
t = 3.80, n = 9,872**, positive in both halves and all four quarters — the only
effect in the project to survive every check. But a long/short round trip is four
fills (~20 bp), so the effect is **one-third of its cost**. Breakeven needs about
1.7 bp per fill; Dhan cash equity is about 5 bp. Longer holds did not help.

### EzAlgo (third-party TradingView indicator)

Its Buy/Sell signal is one Supertrend (ATR 11 × 2, on close).

| Test | Result |
|---|---|
| NSE 5m, 20 tickers | Gross **0.0 bp/trade**; net −10 bp/trade (t ≈ −11 to −12), win 31–33% |
| Walk-forward, 160 settings × 4 timeframes | Nothing robust out of sample; on 5m, "better" settings simply traded less |
| Multiple TP/SL levels (10 exit ladders) | No ladder fixes a zero-edge signal |
| NSE daily long-only | +0.1 to +1.1%/yr vs +5.8 to +9.9%/yr buy-and-hold (two different 5-year windows) |

### Gold — spot XAUUSD, Oct 2021 → Oct 2026 (pre-registered)

Gold rose from $1,759 to $4,166: **buy-and-hold +137%, Sharpe 1.02.**

| EzAlgo, long + short | 5-year return | Verdict |
|---|---|---|
| 1-hour | −7% | Fail |
| 4-hour | +24% | Fail |
| Daily | −14% | Fail |

Long-only made +48% to +79% — all **below** buy-and-hold, and randomly placed
versions of the same in/out pattern matched it 16–55% of the time. Signal accuracy
on gold: about **37% of signals right**; winners average about twice the size of
losers and give back roughly half their peak gain before the exit fires.

### Crypto (5 years, daily)

Strategies beat buy-and-hold on ETH mainly because ETH fell 39% and they sat out
part of the decline; on BTC only RSI edged ahead (+0.9 pp, inside noise). The same
"insurance, not alpha" pattern.

### What it all means

Two things are well established:

1. **Classic single-chart technical signals** (RSI, Bollinger, moving averages,
   MACD, momentum, Supertrend) show no reliable edge after costs on these markets.
2. **Where a real edge was found, costs were the binding constraint**, not signal
   discovery. Profit therefore depends on cost per trade (position size, fewer
   fills, cheaper instruments) at least as much as on the signal.

And one boring result held everywhere: **buying and holding beat every active
strategy tested.**

---

## 11. Bugs found and fixed

| Bug | Effect | Fix |
|---|---|---|
| Cash never updated on fills | False −34% daily loss blocked all buying | Cash synced at all 7 fill sites |
| Backtester charged costs on buys only | Every backtest optimistic (one fell from +1.70% to +0.44%) | Costs on both sides |
| Paper P&L was gross | Flat trades showed ₹0 instead of a cost | Paper now books net P&L |
| Windows QuickEdit | Clicking the console froze the bot; caused a missed square-off | Disabled at startup |
| Trailing stop never connected | Configured but never ran | Wired through the risk manager |
| Wrong trailing stop injected from global config | Trail ran at ~0.39% instead of 0.80% | Bot-specific settings read first; startup prints actual values |
| Position sizer vs risk check | 24 valid buys rejected ("₹15,918 > ₹15,918 max") | Quantity floored before the check |
| EzAlgo: NSE rules active on gold | Gold trades blocked 15:00–midnight IST | Rules limited to NSE/BSE symbols |
| EzAlgo: `reach` name clash | Script would not compile | Variable renamed |
| Dukascopy 429 errors saved as data | 42 corrupt gold files | Fetcher validates every file |

---

## 12. Security and credentials

- **Never commit `.env`.** It is git-ignored; keep it that way.
- **Dhan access tokens expire in 24 hours.** Regenerate rather than reuse, and
  never paste them into chats.
- The **Telegram `.session` file is equivalent to being logged into your Telegram
  account.** Never share or commit it.
- Paper trading needs no credentials at all.
- **Gold from Canada:** trade XAUUSD only through a CIRO-regulated, CIPF-member
  dealer. Avoid offshore unregistered brokers.

---

## 13. Current status and next steps

**Status (27 Nov 2026)**

- Dhan bot: built, reliable, paper-tested. The pre-registered test said **stop**;
  no edge to scale.
- EzAlgo: cleaned and instrumented; failed the 5-year gold test. Being
  paper-traded on TradingView as practice. Results not yet reviewed.

**Recommended next steps, in order**

1. **Review the paper-trading results** (chart with both panels, TradingView History,
   `docs/paper_trade_log.csv`) against the 5-year gold baseline.
2. **Test new ideas in the lab first**, with the pass/fail rules written before the
   results — the gold plan (`docs/GOLD_TEST_PLAN.md`) is a reusable template.
3. **If an edge is ever confirmed, attack costs before scaling:** larger positions
   (brokerage cap), fewer fills, or futures.
4. **If the goal is simply growth,** the evidence favours low-cost buy-and-hold or
   periodic rebalancing over active trading.

---

## 14. File index

| File | Purpose |
|---|---|
| `cli.py` | All commands: backtest, walk-forward, grid search, chart, paper, dhan-live, ibkr-live, crypto-live, day-trade, telegram-setup, fill-quality |
| `config.yaml` | Every setting: tickers per market, strategy parameters, risk limits, costs, Dhan/IBKR/crypto options |
| `scheduler.py` | Scheduled and continuous runs |
| `engine/dhan_live_trader.py` | The main Dhan bot |
| `engine/dhan_paper_trader.py` | Dhan paper broker with size-aware costs |
| `engine/paper_trader.py` | Generic paper trader and backtest fill model |
| `engine/ibkr_live_trader.py` | Interactive Brokers engine |
| `engine/crypto_live_trader.py` | Binance engine |
| `engine/live_trader.py` | Alpaca engine |
| `engine/portfolio.py` | Positions, cash, P&L |
| `engine/risk_manager.py` | Limits, stops, daily-loss guard |
| `engine/notifier.py` | Telegram notifications |
| `engine/rebalancer.py` | Rebalancing |
| `engine/walk_forward.py` | Walk-forward optimiser |
| `engine/charts.py` | Charts |
| `strategies/*.py` | The strategies (section 6) |
| `backtest/runner.py`, `intraday_runner.py` | Backtesters |
| `data/stocks.py`, `crypto.py` | Market data |
| `lab/run_*.py` | Experiments (section 10) |
| `lab/ezalgo/common.py` | Supertrend port + NSE data loader |
| `lab/ezalgo/run_nse.py` | EzAlgo NSE review (intraday + daily vs buy-and-hold) |
| `lab/ezalgo/run_walkforward.py` | EzAlgo walk-forward over 160 settings |
| `lab/ezalgo/run_exit_ladders.py` | Multiple TP/SL ladder test |
| `lab/gold/dukascopy.py` | Spot XAUUSD hourly data fetcher (rate-limit safe) |
| `lab/gold/run_stage1.py` | 5-year gold test, scored against the pre-registered rules |
| `scripts/*.py` | Utilities |
| `tradingview/*.pine` | TradingView indicators (section 9) |
| `docs/COMMANDS.md` | Command reference |
| `docs/CHAT_MEMORY.md` | Detailed running notes and decisions |
| `docs/GOLD_TEST_PLAN.md` | Gold test plan and result |
| `docs/paper_trade_log.csv` | Manual trade log template |
| `start_paper_bot.bat`, `check_paper_status.bat` | Windows launchers |

> **Note on `lab/ezalgo/` and `lab/gold/`:** these were first written in a temporary
> workspace, which was lost in a container restart. They were recreated on 27 Nov
> 2026 from the session record. `run_nse.py`, `run_walkforward.py` and
> `run_exit_ladders.py` were re-run on fresh NSE data and reproduced the original
> conclusions. The gold scripts were checked end to end on synthetic data; a real
> run needs the Dukascopy download first (`python lab/gold/dukascopy.py`, which can
> take about an hour because the source rate-limits).
