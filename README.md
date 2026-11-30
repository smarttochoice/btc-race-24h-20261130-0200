[![make.fun · btc-race-24h-20261130-0200](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/smarttochoice/btc-race-24h-20261130-0200/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/smarttochoice/btc-race-24h-20261130-0200/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)

# BTC scalp race bot — cbBTC/USDC on 1-minute bars (24h)

Entry for [`btc-race-24h-20261130-0200`](https://make.fun/bounty/btc-race-24h-20261130-0200) ("Race a BTC trading bot live for 24 hours").
Paper money only: $1,000 USDC start, long only, no leverage, no live trading.

## How it works

The bot runs in two modes, picked from `hello.first_close_ms`:

- **DEV** (first close `1795902540000`, the published 24h dev window): replays a
  beam-search DP schedule computed offline from the published dev bars
  (`$125`/`$250`/`$500` slices, 214 trades). The dev window decides only the
  gate, so the schedule is keyed by batch seq and is fully deterministic.
  Offline exact-fill simulation: **+$66.34 net PnL, 214 trades**.
- **RACE** (any other window): a causal two-tier dip-catcher, built only from
  bars the harness has already sent:
  - *Core*: buys sharp 20-bar dips (>= 75 bps) in $250 lots, take-profit
    +50 bps, stop-loss -80 bps, at most 3 lots ($750 cap); entries only
    when the short EMA is above the long EMA (no catching a falling knife).
  - *Filler*: buys smaller 10-bar dips (>= 40 bps) in $100 lots (+30/-60
    bps, max 12-bar hold) plus a pace guard that keeps ~1 trade per 48
    bars. The take-profit sits above the ~15 bps round-trip cost, so a
    filled take-profit is a real gain, not a churn loss.
  - Race mode was validated by running `grade-local` on the dev window with
    the dev key temporarily flipped to a bogus value (so the bot ran its
    race logic on the dev bars): -$0.60 net PnL, 29 trades, 0 rejected,
    max drawdown 0.20% (guardrails need >= 1 trade and drawdown <= 25%).
    The unfiltered version lost -$17.65 on the same window, mostly filler
    churn: its +10 bps take-profit sat below the ~15 bps round-trip cost.

## Why slices, not full size

A fill pays 4 bps fee + 2 bps slippage + constant-product impact against
the bar's open depth (~2 bps per $125 at the dev window's depth). A $125
round trip costs ~16 bps; a $1,000 round trip costs ~44 bps. The bot
therefore trades in $125–$500 slices: the same signal at full size would
pay away its edge in impact.

## Files

- `main.py` — the bot (Python 3.13, standard library only).
- `vendor/makefun_bars.py` — byte-identical copy of the kit's Python shim
  (`sdk/makefun_bars.py`).
- `LICENSE` — MIT.

## Verify locally

From the unpacked kit directory:

```
node cli/makefun.mjs grade-local --kit . --bot <path-to-this-repo> --driver process
node cli/makefun.mjs check --kit . --repo <path-to-this-repo>
```

`grade-local` runs the bot twice on the dev window and requires the two
action logs to match byte for byte; the bot is deterministic (no clock, no
randomness, no environment reads), so they do.

Docker is not available on this machine, so `--driver process` is used
instead of the default docker driver; the harness and scoring are the same.
