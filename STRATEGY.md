# STRATEGY.md — BTC Ledger trend-following bot

## Idea in one paragraph

Alts quoted in BTC trend for days at a time, so the bot rides a confirmed uptrend and
sits in BTC when there is none. A round trip costs 0.6% in fees plus the fill at the next
candle's open, so it only trades on a signal big enough to clear that, enters once per
trend, and exits once on a real break. Trading every candle is what kills the momentum
baseline (440 trades, 0.23 BTC of fees, practice score 0.62); this bot makes 3 trades on
the whole practice window.

## Signal

Per asset, all integer arithmetic on pBTC closes (no floats, no randomness):

- **Warm-up:** 48 closes (12 h) before any signal, so the slow average exists.
- **Enter** when all of these hold: close above its 12-candle average (3 h), the
  12-candle average above the 48-candle average (12 h), 6-candle momentum ≥ +1.0%
  and 24-candle momentum ≥ +1.0%. The 1% bars are the point: they clear the 0.6%
  round-trip fee with room for the next-open fill gap, and on a time-reversed
  (downtrend) replay of the practice data they cut false entries to a single trade.
- **Exit** (sell 100% of total holdings, which closes the whole position) only when
  the close falls 2% under the 12-candle average: the trend that justified the entry
  is gone. This is deliberately loose — it is insurance against a sharp collapse, not
  a noise filter.
- **Rest:** after a sell, the asset rests 8 steps (2 h) before it can be bought again.

## Sizing and drawdown control

- **Buy 33% of total holdings per asset.** Three trending assets can be held at once
  (99% maximum exposure) and no single asset dominates, so one asset's dip costs at
  most a third of its own move in equity terms.
- **Drawdown control is the exit plus the sizing.** There is no tight trailing stop:
  v1 had a 2% trailing stop and a sell on a −0.8% six-candle dip, and both fired on
  ordinary 15-minute noise (each asset moves ~0.3–0.45% per candle), churning 23
  trades for a practice score of 0.979 — below hold. Removing them was worth +7.6%
  of score. The loose 2%-under-MA12 exit only fires on a genuine break.
- **Late-window insurance:** if no trade has filled by step 200 and an asset shows
  positive 6-candle momentum (+0.3%), buy 20% of it, so the entry always clears the
  one-filled-trade bar. It never fired on the practice window or its halves; it is a
  small position and only fires late.

## Position tracking (mirroring the replay)

The bot gets no balance from the harness, so it tracks its own BTC balance,
quantities and pending orders exactly as `ledger.ts` does: an order decided on a line
fills at the open of that asset's next candle. Each pending order is resolved when the
asset's next line arrives (using that line's open as the fill price, fee 0.3%) and
treated as rejected when the next line is later than one step. A buy is only sent
when the tracked BTC balance, less pending buy spends, covers it, so the replay never
rejects it for insufficient funds. A pending order always resolves on the asset's
next line, so no second order for that asset can stack behind it.

## Determinism

No randomness, no clock, no network, no floats. The same candles always produce the
same decisions: two runs through the replay simulator gave byte-identical decision
streams (864 lines). Python 3.13, standard library only.

## Practice-window results (288 steps, Dec 1 00:15Z – Dec 4 00:00Z)

Measured with a from-scratch replay simulator that mirrors `ledger.ts` exactly
(BTC quoting, next-open fills in decision order, 0.3% fee, integer floor arithmetic,
end-of-run liquidation, equity curve and worst drawdown). Docker was unavailable, so
`grade-local --driver docker` could not be used; the simulator was validated against
the hold baseline (exactly 1.000000 BTC, as the rules state).

| entry | score (pBTC) | final BTC | worst drawdown | filled trades |
|---|---|---|---|---|
| hold (baseline) | 1,000,000,000,000 | 1.000000 | 0.000% | 0 |
| momentum-python (baseline) | 620,892,344,722 | 0.787967 | 21.203% | 440 |
| this bot, v1 | 979,176,885,616 | 1.001422 | 2.221% | 23 |
| **this bot, v2** | **1,054,744,130,970** | **1.075739** | **1.952%** | **3** |

Split-half check for v2 (guards against overfitting to one half of the window):

| window | score (pBTC) | final BTC | worst drawdown | filled trades |
|---|---|---|---|---|
| first half, steps 0–143 | 991,263,787,981 | 1.001752 | 1.047% | 1 (RAY) |
| second half, steps 144–287 | 1,043,791,036,153 | 1.064517 | 1.947% | 3 |

The strategy wins on the trending half (+4.4% score) and is roughly flat on the
flat half (−0.9%, one early RAY entry that wobbled before recovering). It does not
depend on a single half: it buys each asset once when its trend confirms and holds.

Robustness check: on the practice window played backwards in time (a synthetic
−9% downtrend with realistic volatility), v2 scores 0.9782 (final 0.9957, drawdown
1.76%, 1 trade) — it loses little when alts fall against BTC, because the 1%
momentum bars keep it out of most local bounces.

## What it does not do

No leverage, no shorting (the protocol has none), no cross-asset hedging, no
fitted constants tuned past the first decimal — the parameters are round numbers
chosen for the fee arithmetic (1% entry bars vs a 0.6% round trip, 2% exit band vs
~0.4% per-candle noise, 33% sizing for three assets). The final window is different
days, so the bot is built to be right on the shape of the market (trends persist,
noise does not) rather than on any particular price level in the practice data.
