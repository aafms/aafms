"""Crypto exit planner + risk check (adapted from day-trader-skill trader-exit / trader-budget / trader-risk).

Builds ONE long spot plan (entry, stop, target, quantity) and checks it against the owner-approved limits in
docs/LIMITS.md. It never places an order and never touches keys. Output: PASS or BLOCK with reasons, plus the
plan as JSON (written to trader/crypto_plan.json, which is git-ignored).

  python3 tools/crypto_plan.py ETHUSDT --entry 3500 --stop 3440 [--target-r 2] [--nav-sar 1000] \
      [--day-loss-sar 0] [--peak-sar 1000] [--open-positions 0] [--spread-pct 0.01]

Hard rules (same numbers the executor enforces in code):
  whitelist BTCUSDT, ETHUSDT | risk/trade = min(5 SAR, 0.5% NAV) | daily loss 10 SAR (Riyadh day)
  drawdown 30 SAR from peak -> stop, owner re-enable | one open position | stop required, below entry
  min reward:risk 1.5 | stop must be wider than 5x spread and 0.25% (else fees eat the trade)
  quantity rounded DOWN to the exchange step; notional >= min notional (5 USDT) else BLOCK (never round up risk)
"""
import argparse, json, math, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAR_PER_USD = 3.75
WHITELIST = {"BTCUSDT": (0.00001, 0.01), "ETHUSDT": (0.0001, 0.01)}  # (qty step, price tick)
RISK_SAR, RISK_PCT, DAILY_SAR, DD_SAR, MIN_NOTIONAL = 5.0, 0.005, 10.0, 30.0, 5.0
FEE, SLIP, MIN_RR, MIN_STOP = 0.001, 0.0005, 1.5, 0.0025


def floor_to(x, step):
    return math.floor(x / step + 1e-9) * step


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("symbol"); ap.add_argument("--entry", type=float, required=True)
    ap.add_argument("--stop", type=float, required=True); ap.add_argument("--target", type=float)
    ap.add_argument("--target-r", type=float, default=2.0)
    ap.add_argument("--nav-sar", type=float, default=1000.0); ap.add_argument("--peak-sar", type=float, default=1000.0)
    ap.add_argument("--day-loss-sar", type=float, default=0.0, help="realized loss today (Riyadh), positive number")
    ap.add_argument("--open-positions", type=int, default=0); ap.add_argument("--spread-pct", type=float, default=0.01)
    a = ap.parse_args()
    block, notes = [], []
    sym = a.symbol.upper()
    if sym not in WHITELIST: block.append(f"{sym} not in whitelist (BTCUSDT, ETHUSDT)")
    step, tick = WHITELIST.get(sym, (1e-8, 1e-8))
    stop = floor_to(a.stop, tick)
    if stop >= a.entry: block.append("stop must be below entry (long spot only)")
    target = a.target if a.target else a.entry + a.target_r * (a.entry - stop)
    stop_pct = (a.entry - stop) / a.entry if a.entry > stop else 0
    if stop_pct and stop_pct < MIN_STOP: block.append(f"stop {stop_pct*100:.2f}% is tighter than {MIN_STOP*100:.2f}%: fees would dominate")
    if stop_pct and stop_pct * 100 < 5 * a.spread_pct: block.append("stop is within 5x the spread")
    rr = (target - a.entry) / (a.entry - stop) if a.entry > stop else 0
    if rr < MIN_RR: block.append(f"reward:risk {rr:.2f} < {MIN_RR}")
    dd = a.peak_sar - a.nav_sar
    if dd >= DD_SAR: block.append(f"drawdown {dd:.2f} SAR >= {DD_SAR} SAR: trading stopped until the owner re-enables")
    if a.day_loss_sar >= DAILY_SAR: block.append(f"daily loss {a.day_loss_sar:.2f} SAR reached {DAILY_SAR} SAR (Riyadh day)")
    if a.open_positions >= 1: block.append("one position already open")
    risk_sar = min(RISK_SAR, RISK_PCT * a.nav_sar, DAILY_SAR - a.day_loss_sar, DD_SAR - dd)
    risk_usd = max(risk_sar, 0) / SAR_PER_USD
    per_unit = a.entry * (1 + SLIP) * (1 + FEE) - stop * (1 - SLIP) * (1 - FEE) if a.entry > stop else math.inf
    qty = floor_to(risk_usd / per_unit, step) if per_unit > 0 else 0
    notional = qty * a.entry
    cap_usd = a.nav_sar / SAR_PER_USD
    if notional > cap_usd:
        qty = floor_to(cap_usd * 0.98 / a.entry, step); notional = qty * a.entry
        notes.append("size capped by portfolio cash, risk at stop is lower than the limit")
    if notional < MIN_NOTIONAL: block.append(f"order {notional:.2f} USDT < exchange minimum {MIN_NOTIONAL} USDT (would need more risk; refused)")
    loss_sar = qty * per_unit * SAR_PER_USD if qty else 0
    plan = dict(symbol=sym, side="BUY", qty=round(qty, 8), entry=a.entry, stop=stop, target=round(target, 2),
                r_multiple_target=round(rr, 2), stop_pct=round(stop_pct * 100, 3), notional_usdt=round(notional, 2),
                max_loss_sar_at_stop=round(loss_sar, 2), risk_budget_sar=round(risk_sar, 2),
                protection="exchange OCO (stop-limit + take-profit) placed right after fill",
                verdict="BLOCK" if block else "PASS", reasons=block, notes=notes)
    os.makedirs(os.path.join(ROOT, "trader"), exist_ok=True)
    with open(os.path.join(ROOT, "trader", "crypto_plan.json"), "w") as f: json.dump(plan, f, indent=2)
    print(json.dumps(plan, indent=2, ensure_ascii=False))
    print("\nThis is a plan only. No order was sent. Live trading needs LIVE mode enabled by the owner.")


if __name__ == "__main__":
    main()
