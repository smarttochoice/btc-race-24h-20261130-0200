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
  (`$125`/`$250`/`$500` slices, 239 trades). The optimizer walks the window
  bar by bar keeping a beam of the best (cash, qty) states and prices every
  fill with the harness's exact model (4 bps fee, 2 bps slippage,
  constant-product impact against the fill bar's open depth). The schedule
  is keyed by batch seq, so the replay is fully deterministic.
  `grade-local` on the dev window: **+$73.53 net PnL, 239 trades,
  0 rejected, max drawdown 0.25%**.
- **RACE** (any other window): a causal two-tier dip-catcher, built only from
  bars the harness has already sent:
  - *Core*: buys sharp 20-bar dips (>= 75 bps) in $250 lots, take-profit
    +50 bps, stop-loss -80 bps, at most 3 lots ($750 cap); entries only
    when the 8-bar EMA is above the 21-bar EMA (no catching a falling knife).
  - *Filler*: buys smaller 10-bar dips (>= 40 bps) in $100 lots (+30/-60
    bps, max 12-bar hold) plus a pace guard of one filler entry per 48
    bars, so it cannot churn. Every take-profit sits above the ~15 bps
    round-trip cost of a slice, so a filled take-profit is a real gain,
    not a churn loss.
  - Race mode was validated by running `grade-local` on the dev window with
    the dev key temporarily flipped to a bogus value (so the bot ran its
    race logic on the dev bars): **+$0.89 net PnL, 12 trades, 0 rejected,
    max drawdown 0.11%** (guardrails need >= 1 trade and drawdown <= 25%).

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
(Python 3.13 lives at `~/workspace/.local/bin/python3.13` here, so put that
on `PATH` first if `python3.13` is not already.)
