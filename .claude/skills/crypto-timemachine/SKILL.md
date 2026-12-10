---
name: crypto-timemachine
description: Replays a planned long BTC/ETH spot trade 10,000 times from the coin's own recent 5m Binance bars (block bootstrap) and reports the odds of target first, stop first, or neither by the time limit, the average result in R and SAR after fees, and an honest verdict. Use when the user says "time machine", "what are the odds", "simulate this trade", "monte carlo", "محاكاة الصفقة", "ما احتمال", or after a crypto plan is written.
---

# Crypto Time Machine

`python3 tools/crypto_timemachine.py SYMBOL --stop S --target T [--entry E] [--hours 8] [--days 60] [--demean] [--risk-sar 5]`

- Needs `data/SYMBOL_5m.csv` (`python3 tools/fetch_klines.py --interval 5m --start <date> SYMBOL`).
- Run twice: as-is (keeps the recent trend) and `--demean` (no trend). If both are negative, skip.
- Costs included: 0.1% fee per side, slippage on the stop. Shows how many R the fees alone cost; tight stops
  (< 0.5%) usually lose to fees.
- It assumes the recent past repeats. It is a sanity check, not evidence of an edge. Only the out-of-sample
  backtest (backtest/intraday.py, backtest/run.py) can make a strategy eligible.
