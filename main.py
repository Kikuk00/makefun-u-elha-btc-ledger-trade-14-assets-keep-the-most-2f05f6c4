# BTC Ledger bot: trend following on ETH, SOL and RAY quoted in BTC.
#
# Idea: alts vs BTC trend for days at a time, so ride a confirmed uptrend and sit in BTC
# when there is none. A round trip costs 0.6% in fees plus the next-open fill gap, so the
# bot only trades on a signal that is big enough to clear that, enters once per trend, and
# exits once on a reversal instead of trading every candle (whipsaw is what kills the
# momentum baseline: 440 trades, 0.23 BTC of fees, score 0.62 on the practice window).
#
# What the practice window taught (v1 -> v2): v1's sensitive exits - a 2% trailing stop
# and selling on a -0.8% six-candle dip - fired on ordinary 15-minute noise (each asset
# moves ~0.3-0.45% per candle) and churned 23 trades for a score of 0.979, below hold.
# Removing both exits and exiting only when the close breaks 2% under its 12-candle
# average cut the bot to 3 trades and lifted the practice score to ~1.055. The exit is
# deliberately loose: it is insurance against a sharp collapse, not a noise filter.
#
# Signal (per asset, all integer arithmetic on pBTC closes, no floats, no randomness):
#   - warm up 48 closes (12 h) so the slow average exists.
#   - enter when close > MA12 > MA48 and 6-candle momentum >= +1.0% and 24-candle
#     momentum >= +1.0%: price above both averages and rising on two horizons. The 1%
#     bars are the point: they clear the 0.6% round-trip fee with room for the fill gap,
#     and on a time-reversed (downtrend) replay they cut false entries to one.
#   - exit (sell 100%) only when close falls 2% under MA12: the trend is truly broken.
#   - after a sell, the asset rests 8 steps (2 h) before it can be bought again.
#   - size: buy 33% of total holdings per asset, so three trending assets can be held at
#     once and no single asset dominates; a buy is only sent when the tracked BTC balance
#     (less pending buy spends) covers it, so the replay never rejects it.
#   - late-window insurance: if no trade has filled by step 200 and an asset shows any
#     positive 6-candle momentum, buy 20% of the strongest such asset, so the entry always
#     clears the one-filled-trade bar. This is a small position and only fires late.
#
# Position tracking mirrors the replay exactly (RULES.txt / ledger.ts): an order decided
# on a line fills at the open of that asset's next candle (the next line 15 minutes later);
# a buy's spend leaves the BTC balance at the fill, a sell's proceeds arrive at the fill.
# The bot therefore tracks its own BTC balance, quantities and pending orders, resolving
# each pending order when the asset's next line arrives (using that line's open as the fill
# price) and treating it as rejected when the next line is later than one step. A pending
# order always resolves on the asset's next line, so no second order for that asset can
# stack behind it.
#
# Protocol (agent-fun/btc-ledger/v1): one JSON object per line in, one decision per line
# out, flushed before the next line is read; malformed lines are answered hold; exit
# cleanly at EOF. Deterministic: no randomness, no time, no network, stdlib only.

import json
import sys

STEP_MS = 15 * 60_000
PBTC = 10 ** 12
START_PBTC = PBTC

# --- strategy parameters (all in whole basis points where a percent is meant) ---
WARMUP = 48            # closes needed before any signal (12 h)
MA_FAST = 12           # fast average length, candles (3 h)
MA_SLOW = 48           # slow average length, candles (12 h)
ENTER_MOM6_BPS = 100   # +1.0% over 6 candles (1.5 h) to enter
ENTER_MOM24_BPS = 100  # +1.0% over 24 candles (6 h) to enter
EXIT_MA_BAND_BPS = 200  # exit when close is 2.0% under the fast average
BUY_PCT = 33           # percent of total holdings per entry
COOLDOWN_STEPS = 8     # steps to rest an asset after selling it (2 h)
LATE_STEP = 200        # step from which the one-trade insurance may fire
LATE_MOM6_BPS = 30     # +0.3% over 6 candles for the insurance entry
LATE_PCT = 20
HIST_LEN = max(MA_SLOW, 25)  # closes kept: the slow average, and the 24-candle lookback

HOLD = {"action": "hold"}


def bps_move(new, old):
    """(new - old) / old in basis points, integer floor; old > 0 always."""
    return (new - old) * 10000 // old


class AssetState:
    __slots__ = ("closes", "qty", "pending", "cooldown_until")

    def __init__(self):
        self.closes = []          # closes, oldest first, capped at HIST_LEN
        self.qty = 0              # units held, in 10^-12 units
        self.pending = None       # (side, amount, t) amount: buy spend pBTC / sell qty
        self.cooldown_until = -1  # step index before which no new buy


class Bot:
    def __init__(self):
        self.btc = START_PBTC
        self.assets = {}
        self.latest = {}          # asset -> latest close (pBTC per unit)
        self.step = -1            # step index, counted from the first line's t
        self.last_t = None
        self.filled_trades = 0

    def equity(self):
        e = self.btc
        for a, st in self.assets.items():
            if st.qty > 0:
                e += st.qty * self.latest[a] // PBTC
        return e

    def pending_buy_spend(self):
        return sum(st.pending[1] for st in self.assets.values()
                   if st.pending is not None and st.pending[0] == "buy")

    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t, open_, close = c.get("asset"), c.get("t"), c.get("open"), c.get("close")
        if not isinstance(asset, str) or type(t) is not int:
            return HOLD
        if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
                and isinstance(close, str) and close.isascii() and close.isdigit()):
            return HOLD
        if len(open_) > 20 or len(close) > 20:
            return HOLD
        o, k = int(open_), int(close)
        if o <= 0 or k <= 0:
            return HOLD

        if self.last_t is None or t != self.last_t:
            self.step += 1
            self.last_t = t
        self.latest[asset] = k
        st = self.assets.setdefault(asset, AssetState())
        st.closes.append(k)
        if len(st.closes) > HIST_LEN:
            st.closes.pop(0)

        # Resolve the pending order for this asset: it filled at this candle's open when
        # this is the very next step, and was rejected when the next line is later.
        if st.pending is not None:
            side, amount, pt = st.pending
            st.pending = None
            if t == pt + STEP_MS:
                if side == "buy":
                    qty = (amount * 9970 // 10000) * PBTC // o
                    if qty > 0:
                        self.btc -= amount
                        st.qty += qty
                        self.filled_trades += 1
                else:
                    gross = amount * o // PBTC
                    self.btc += gross * 9970 // 10000
                    st.qty -= amount
                    self.filled_trades += 1
            # else: no candle at the next step, the order was rejected; nothing changed.
            if st.qty <= 0:
                st.qty = 0

        closes = st.closes
        n = len(closes)
        if n < WARMUP:
            return HOLD
        ma_fast = sum(closes[-MA_FAST:]) // MA_FAST
        ma_slow = sum(closes[-MA_SLOW:]) // MA_SLOW
        mom6 = bps_move(k, closes[-7])
        mom24 = bps_move(k, closes[-25])

        if st.qty > 0:
            # The only exit: the close has broken 2% under the fast average, so the
            # trend that justified the entry is gone. Anything tighter fired on noise.
            if k * 10000 < ma_fast * (10000 - EXIT_MA_BAND_BPS):
                # Full exit: sell 100% of total holdings sells the whole position.
                want = self.equity()
                sell_qty = want * PBTC // k
                if sell_qty <= 0:
                    return HOLD
                sell_qty = min(sell_qty, st.qty)
                st.pending = ("sell", sell_qty, t)
                st.cooldown_until = self.step + COOLDOWN_STEPS
                return {"action": "sell", "pct": 100}
            return HOLD

        # Not holding: enter on a confirmed uptrend.
        uptrend = k > ma_fast and ma_fast > ma_slow
        if self.step < st.cooldown_until:
            return HOLD
        enter = uptrend and mom6 >= ENTER_MOM6_BPS and mom24 >= ENTER_MOM24_BPS
        pct = BUY_PCT
        if not enter and self.filled_trades == 0 and self.step >= LATE_STEP and mom6 >= LATE_MOM6_BPS:
            enter = True
            pct = LATE_PCT
        if not enter:
            return HOLD
        e = self.equity()
        spend = e * pct // 100
        avail = self.btc - self.pending_buy_spend()
        if spend > avail:
            pct = avail * 100 // e
            if pct < 20:
                return HOLD
            spend = e * pct // 100
        if spend <= 0:
            return HOLD
        st.pending = ("buy", spend, t)
        return {"action": "buy", "pct": pct}


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
