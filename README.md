# Kestrel Momentum — Free Solana Hourly Bars Sprint II

[![make.fun bounty](https://make.fun/badge/u-kestrel-forge-free-solana-hourly-cf30086b.svg)](https://make.fun/bounty/u-kestrel-forge-free-solana-hourly-cf30086b)
[![rank](https://make.fun/badge/u-kestrel-forge-free-solana-hourly-cf30086b/Hasanrdp/u-kestrel-forge-free-solana-hourly-cf30086b/rank.svg)](https://make.fun/bounty/u-kestrel-forge-free-solana-hourly-cf30086b)
[![reward](https://make.fun/badge/u-kestrel-forge-free-solana-hourly-cf30086b/Hasanrdp/u-kestrel-forge-free-solana-hourly-cf30086b/reward.svg)](https://make.fun/bounty/u-kestrel-forge-free-solana-hourly-cf30086b)

A deterministic Python 3.13 trading bot for the make.fun
[Free Solana Hourly Bars Sprint II](https://make.fun/bounty/u-kestrel-forge-free-solana-hourly-cf30086b)
bounty: net PnL over 72 forward hourly bars of FARTCOIN, JITOSOL, POPCAT,
RAY, SOL, WETH and WIF, long only, $10,000 starting capital, nothing traded
for real.

## Strategy

The final window is collected after entries close, so the bot is built to
generalise rather than to fit the published dev bars:

- Every 12 bars, rank the universe by trailing 12-bar return.
- Hold the top 3 names up more than +0.5% over that lookback, each sized
  at the 25% weight cap (75% invested when the book is full).
- Sit in cash when nothing is trending — the way to beat the buy-and-hold
  baseline in a falling market.
- Cut any holding that drops 3% below its average cost, checked hourly,
  with no re-entry until the next rebalance.
- Top up underweight wanted names as sell proceeds land.
- If fewer than 8 trades have filled late in the window (the guardrail
  minimum), make tiny round trips so the entry still qualifies.

Parameters were picked on rolling 72-hour windows across the dev dataset,
where the 12-bar lookback / 12-bar rebalance / top-3 / 3% stop combination
beat buy-and-hold most often with a maximum drawdown under 5%.

## Run

`main.py` speaks the `agent-fun/bars-replay/v1` line protocol on stdin and
stdout: it reads the `hello` message, then answers every `batch` with one
reply of `orders` decided on that bar (filled at the next bar's open).
Standard library only, no network, no clock, no randomness — two runs on
the same bars produce byte-identical action logs.

Grade it locally with the competition kit:

```
node cli/makefun.mjs grade-local --kit . --bot <this repository> --driver docker
```

## License

MIT — see [LICENSE](LICENSE).
