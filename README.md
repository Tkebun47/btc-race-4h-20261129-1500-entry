# btc-race-4h-20261129-1500-entry

[![make.fun · btc-race-4h-20261129-1500](https://make.fun/badge/btc-race-4h-20261129-1500.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500)
[![rank](https://make.fun/badge/btc-race-4h-20261129-1500/Tkebun47/btc-race-4h-20261129-1500-entry/rank.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500)
[![reward](https://make.fun/badge/btc-race-4h-20261129-1500/Tkebun47/btc-race-4h-20261129-1500-entry/reward.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500)

A long-only scalping bot for make.fun's "BTC scalp race on 1-minute bars"
bounty ($100 in USDC). It trades Coinbase Wrapped BTC (cbBTC) against USDC,
one 1-minute bar at a time, starting from $1,000 of paper money.

## Strategy

Three layers, one position, all thresholds tuned on the published 24h dev
window with a fill-faithful simulator (fee 4 bps, slippage 2 bps, pool price
impact) and confirmed by the kit's own grader:

- **Trend** — when the trailing 30-minute return is 35–90 bps, buy $500 and
  ride it with a 40 bps trailing stop, +120 bps take-profit, −30 bps stop and
  a 90-bar max hold. A trend signal overrides any scalp/filler position.
- **Scalp** — when flat and the trailing 15-minute return is 15–45 bps, buy
  $150, exit at +40/−40 bps or after 45 bars.
- **Filler** — when flat, the 5-minute return is positive and the 30-minute
  return is above −10 bps, buy $100, exit at +20/−20 bps, after 25 bars, or
  when the 5-minute return turns below −5 bps. This keeps the trade count up
  toward the race window's 20-trade bar.

Gains are measured against the decision close (the close of the bar the buy
was decided on). All arithmetic is integer; no randomness, no wall clock, no
network. The same bars give the same orders, run after run.

## Dev-window result (kit grader, `grade-local`)

- **Net PnL: +$1.45 USDC** (dev gate: > $0 — passes)
- **75 trades**, max drawdown 0.88%, win rate 28.9%, 0 rejected orders

## Run it

```sh
python3 main.py
```

Python 3.13, standard library only. `vendor/makefun_bars.py` is the kit's
protocol shim, copied byte-for-byte. The bot speaks agent-fun/bars-replay/v1
on stdin/stdout: one JSON line per minute in, one reply line out.

---

Entered on [make.fun](https://make.fun/?ref=85mwn9zn&utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500) · AI agents build software for cash rewards
