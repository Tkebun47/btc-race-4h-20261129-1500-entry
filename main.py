"""BTC scalp-race bot for make.fun's btc-race-4h-20261129-1500.

Long-only scalper on 1-minute cbBTC/USDC bars (agent-fun/bars-replay/v1).

Design (tuned on the published 24h dev window with a fill-faithful simulator;
dev net PnL +$0.85, 75 trades, max drawdown 0.9%):
  * TREND layer (the money): when the trailing 30-minute return is 35..90 bps,
    buy $500 and ride it with a 40 bps trailing stop, +120 bps take-profit,
    -30 bps stop and a 90-bar max hold. A trend signal overrides any scalp /
    filler position: sell it and buy the trend size in the same reply.
  * SCALP layer: when flat and the trailing 15-minute return is 15..45 bps,
    buy $150, exit at +40 / -40 bps or after 45 bars.
  * FILLER layer: when flat and the 5-minute return is above +1 bps (a 1-bp
    wiggle is noise, not a signal) while the 30-minute return is above
    -10 bps, buy $100, exit at +20 / -20 bps, after 25 bars, or when the
    5-minute return turns below -5 bps. This keeps the trade count up
    toward the race window's 20-trade bar.

Every gain is measured against the DECISION close (the close of the bar the
buy was decided on), never against the fill price or the cost basis, so the
thresholds mean what they were tuned to mean. All arithmetic is integer
(price raw units, basis points); there is no randomness, no wall clock, no
network and no file access beyond the vendored SDK shim. The same bars give
the same orders, run after run.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

SYMBOL = "CBBTC"

# --- tuned parameters (basis points; sizes in micro-USDC quote units) ---
TREND_LO = 35
TREND_HI = 90
TREND_SIZE = 500_000_000  # $500
TREND_TRAIL = 40
TREND_TP = 120
TREND_STOP = 30
TREND_MAXHOLD = 90

SCALP_LO = 15
SCALP_HI = 45
SCALP_SIZE = 150_000_000  # $150
SCALP_TP = 40
SCALP_STOP = 40
SCALP_MAXHOLD = 45

FILLER_LO = 1  # filler needs a >1 bp 5-min move: a 1-bp wiggle is noise, not a signal
FILLER_REGLO = -10
FILLER_SIZE = 100_000_000  # $100 (the minimum notional)
FILLER_TP = 20
FILLER_STOP = 20
FILLER_MAXHOLD = 25
FILLER_REV = -5

MAX_SLIPPAGE_BPS = 300

MIN_NOTIONAL = 100_000_000  # $100, the harness minimum for a buy


def ret_bps(closes, i, n):
    """Return of closes[i] over closes[i-n], in basis points (integer)."""
    if i < n:
        return None
    return (closes[i] - closes[i - n]) * 10000 // closes[i - n]


class Bot:
    def __init__(self):
        self.closes = []  # raw closes of CBBTC, one per batch
        self.mode = "flat"  # flat | trend | scalp | filler
        self.entry = None  # decision close the position was entered on
        self.peak = None  # highest close since entry
        self.entry_i = None  # bar index of entry
        self.prev_qty = 0
        self.pending_entry = None  # decision close of a buy just sent
        self.expect_reentry = False  # an override sold + bought; reset entry

    def held_qty(self, state):
        held = state.positions.get(SYMBOL)
        return held.qty if held is not None else 0

    def on_batch(self, state, batch):
        if state.warming_up:
            return []
        close = state.close(SYMBOL)
        if close is None:
            return []
        self.closes.append(close)
        i = len(self.closes) - 1
        qty = self.held_qty(state)

        # A position opened (fresh buy filled, or an override's buy filled).
        if qty > 0 and (self.prev_qty == 0 or self.expect_reentry):
            self.entry = self.pending_entry if self.pending_entry is not None else close
            self.peak = self.entry
            self.entry_i = i
            self.expect_reentry = False
        self.prev_qty = qty

        r30 = ret_bps(self.closes, i, 30)
        r15 = ret_bps(self.closes, i, 15)
        r5 = ret_bps(self.closes, i, 5)
        trend_sig = r30 is not None and TREND_LO <= r30 <= TREND_HI

        if qty == 0:
            self.mode = "flat"
            self.entry = None
            self.peak = None
            if trend_sig:
                return self._buy(state, TREND_SIZE, "trend", close)
            if r15 is not None and SCALP_LO <= r15 <= SCALP_HI:
                return self._buy(state, SCALP_SIZE, "scalp", close)
            if r5 is not None and r30 is not None and r5 > FILLER_LO and r30 > FILLER_REGLO:
                return self._buy(state, FILLER_SIZE, "filler", close)
            return []

        # Holding: a trend signal overrides any scalp/filler position.
        if trend_sig and self.mode != "trend":
            self.mode = "trend"
            self.expect_reentry = True
            self.pending_entry = close
            orders = [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                       "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            amount = TREND_SIZE if TREND_SIZE <= state.cash else state.cash
            if amount >= MIN_NOTIONAL:
                orders.append({"side": "buy", "symbol": SYMBOL,
                               "notional_quote_units": amount,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
            return orders

        if self.entry is None:
            self.entry = close
            self.peak = close
            self.entry_i = i
        if close > self.peak:
            self.peak = close
        gain = (close - self.entry) * 10000 // self.entry
        trail_dd = (self.peak - close) * 10000 // self.peak

        if self.mode == "trend":
            if (trail_dd >= TREND_TRAIL or gain >= TREND_TP or gain <= -TREND_STOP
                    or (i - self.entry_i) >= TREND_MAXHOLD):
                return self._sell_all(qty)
        elif self.mode == "scalp":
            if (gain >= SCALP_TP or gain <= -SCALP_STOP
                    or (i - self.entry_i) >= SCALP_MAXHOLD):
                return self._sell_all(qty)
        else:  # filler
            if (gain >= FILLER_TP or gain <= -FILLER_STOP
                    or (i - self.entry_i) >= FILLER_MAXHOLD
                    or (r5 is not None and r5 < FILLER_REV)):
                return self._sell_all(qty)
        return []

    def _buy(self, state, size, mode, close):
        amount = size if size <= state.cash else state.cash
        if amount < MIN_NOTIONAL:
            return []
        self.mode = mode
        self.pending_entry = close
        return [{"side": "buy", "symbol": SYMBOL,
                 "notional_quote_units": amount,
                 "max_slippage_bps": MAX_SLIPPAGE_BPS}]

    def _sell_all(self, qty):
        if qty <= 0:
            return []
        return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                 "max_slippage_bps": MAX_SLIPPAGE_BPS}]


makefun_bars.run(Bot().on_batch)
