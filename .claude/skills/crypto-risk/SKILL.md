---
name: crypto-risk
description: Exit planner, position sizer and risk check for one long Binance spot trade, enforcing the owner-approved limits (BTCUSDT/ETHUSDT only, min(5 SAR, 0.5% NAV) per trade, 10 SAR daily loss on the Riyadh day, 30 SAR drawdown from peak, one open position, reward:risk >= 1.5, stop wider than 0.25% and 5x spread). Prints PASS or BLOCK. Use when the user says "size this", "where's my stop", "risk check", "is this safe", "كم الكمية", "فحص المخاطر", or before any decision card.
---

# Crypto risk check

`python3 tools/crypto_plan.py SYMBOL --entry E --stop S [--target T | --target-r 2] --nav-sar N --peak-sar P --day-loss-sar L --open-positions K`

- Quantity is rounded DOWN to the exchange step; if the order would be below the 5 USDT minimum it BLOCKs
  rather than taking more risk.
- Writes trader/crypto_plan.json (git-ignored). Sends nothing.
- The same limits are hard-coded in executor/freqtrade/user_data/strategies/S2BreakoutV1.py; this tool is the
  pre-trade check, the executor is the enforcement. Limits change only with the owner's explicit approval in
  docs/LIMITS.md — never to "speed up" doubling.
