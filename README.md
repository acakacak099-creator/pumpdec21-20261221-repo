# Pump.fun 6H Paper Sprint (Dec 21) — Second-Wave Flow Rider

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a/acakacak099-creator/pumpdec21-20261221-repo/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a/acakacak099-creator/pumpdec21-20261221-repo/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-21-e01d521a)

Deterministic paper-trading bot for make.fun's `pumpfun-replay` template
(`pumpfun-forward-6h`, ranked by net PnL). Paper money only.

## Strategy

Most new bonding-curve coins die within minutes. The ones that run tend to
show a fingerprint early: many distinct buyers, buy volume dwarfing sell
volume, and a price that climbed steadily instead of in one vertical spike.

- **Entry (second-wave confirmation):** coin aged 25–2000 slots, ≥16 buys from
  ≥10 distinct wallets, buy volume ≥5× sell volume, real reserves 5–50 SOL,
  price up 10–85% from first print. Stake 0.20 SOL, capped by the curve size
  limit, 0.02 SOL floor. (Dev-window tuning: looser filters overtraded —
  170 coins, −2.01 SOL; this selective set traded 48 coins.)
- **Exit (discipline, not hope):** +85% take profit, −12% stop loss, trailing
  give-back to 80% of peak while green, or a ~60-minute time stop so capital
  recycles into fresh candidates (which also clears the ≥20-coin round-trip
  guardrail organically).
- **Determinism:** pure function of the event stream — no clock, no network,
  no unseeded randomness; both grader executions produce identical orders.

`vendor/makefun_bot.py` is the kit's Python SDK shim, vendored unmodified.
