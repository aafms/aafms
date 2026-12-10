---
name: crypto-daytrade
description: Crypto day-trading workflow for the Binance Spot portfolio (BTCUSDT, ETHUSDT). Adapts the day-trader-skill pack (US stocks/Alpaca) to 24/7 crypto: session anchor, opening-range breakout on 15m bars, stop/target plan, time-machine check, risk check against the owner's approved limits. Use when the user says "day trade", "intraday", "opening range", "scalp", "مضاربة يومية", "تداول يومي", or asks whether a short-term crypto setup is worth taking.
---

# Crypto day-trade workflow (research and planning only)

This skill never places orders and never reads API keys. Real orders go only through the central executor
(executor/freqtrade) after the owner enables LIVE mode. Report in Arabic. A simulation is never a real trade.

## Differences from the stock pack (why it was adapted, not copied)
| Stock pack (trader-*) | Crypto version |
|---|---|
| NYSE session 09:30–16:00, flat by close | 24/7. Session = anchor + hours: `utc0` (03:00 Riyadh) or `ny_open` (US stock open, 13:30/14:30 UTC), flat after 8h |
| Yahoo 1m/5m bars | Binance data-api.binance.vision 15m/5m (`tools/fetch_klines.py --interval 15m`) |
| Dollars, whole shares | SAR, quantity rounded down to the coin's step size, min notional 5 USDT |
| Alpaca bracket order | Binance OCO (stop-limit + take-profit), placed by the executor right after the fill |
| trader-risk blocks crypto | crypto-risk enforces docs/LIMITS.md: 5 SAR/trade, 10 SAR/day, 30 SAR drawdown, one position, BTC/ETH only |

## Steps
1. Data: `python3 tools/fetch_klines.py --interval 15m --start 2021-01-01 BTCUSDT ETHUSDT` and
   `--interval 5m --start <60 days ago>` for the time machine.
2. Strategy evidence first: `python3 backtest/intraday.py`. It selects one ORB variant on DEV (2021–2023) and
   runs EVAL (2024+) once. If the verdict is NOT eligible, stop here: intraday trading is not allowed live.
   Results are recorded in docs/STRATEGIES.md.
3. Entry: only on a closed 15m bar above the opening-range high, inside the entry window.
4. Plan and risk: `/crypto-risk` (tools/crypto_plan.py) → PASS or BLOCK.
5. Odds check: `/crypto-timemachine` (tools/crypto_timemachine.py), with and without `--demean`.
6. Decision card in docs/decisions/, risk-reviewer veto, then the executor. Never average down, never widen a stop.
