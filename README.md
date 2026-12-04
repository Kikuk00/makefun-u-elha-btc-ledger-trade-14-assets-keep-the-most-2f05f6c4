[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Kikuk00/makefun-u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Kikuk00/makefun-u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[Bounty page](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

# BTC Ledger trend bot

A Python 3.13 (stdlib only) trading bot for the BTC Ledger bounty. It starts with
1 BTC of paper money and trades ETH, SOL and RAY against BTC on 15-minute candles,
answering one JSON decision per candle line on stdin/stdout.

Strategy: ride a confirmed uptrend, sit in BTC when there is none. It buys 33% of
total holdings per asset when the close is above its 12- and 48-candle averages with
+1% momentum on both 6- and 24-candle horizons, and sells only when the close breaks
2% under the 12-candle average. It tracks its own BTC balance, positions and pending
orders by mirroring the replay's fill rules, and it is fully deterministic — no
randomness, no network, no floats.

Practice window (Dec 1–4, 288 steps): score **1.054744 BTC** (final 1.075739 BTC,
worst drawdown 1.952%, 3 filled trades), vs 1.000000 for the hold baseline and
0.620892 for the momentum baseline. See `STRATEGY.md` for the full write-up,
split-half results and the downtrend robustness check.
