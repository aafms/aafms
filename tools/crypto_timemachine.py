"""Crypto Time Machine — replay a planned long trade thousands of times before risking money.

Idea adapted from day-trader-skill's trader-timemachine, rewritten for 24/7 Binance spot:
  1. Monte Carlo: rebuild the next `hours` of price 10,000 times from the coin's own recent 5m returns
     (block bootstrap of 1-hour blocks to keep short-term clustering), starting at the entry price.
  2. Outcome per path: target first, stop first, or neither by the time limit (then marked at the last price).
  3. Costs: 0.1% fee per side + slippage on the stop. Results in R (risk units) and SAR at a given risk.

Usage:
  python3 tools/crypto_timemachine.py ETHUSDT --entry 3500 --stop 3440 --target 3620 --hours 8 [--risk-sar 5]
  (--entry omitted = last 5m close). Needs data/{SYMBOL}_5m.csv (tools/fetch_klines.py --interval 5m).
The simulation assumes the recent past is representative. It is a sanity check, not a forecast.
"""
import argparse, csv, math, os, random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("symbol")
    ap.add_argument("--entry", type=float)
    ap.add_argument("--stop", type=float, required=True)
    ap.add_argument("--target", type=float, required=True)
    ap.add_argument("--hours", type=float, default=8)
    ap.add_argument("--days", type=int, default=60, help="lookback for returns")
    ap.add_argument("--paths", type=int, default=10000)
    ap.add_argument("--fee", type=float, default=0.001)
    ap.add_argument("--slip", type=float, default=0.0002)
    ap.add_argument("--risk-sar", type=float, default=5.0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--demean", action="store_true", help="remove the lookback drift (neutral market view)")
    a = ap.parse_args()
    with open(os.path.join(ROOT, "data", f"{a.symbol}_5m.csv")) as f:
        r = csv.reader(f); next(r)
        bars = [(float(x[2]), float(x[3]), float(x[4])) for x in r]  # high, low, close
    bars = bars[-a.days * 288:]
    entry = a.entry or bars[-1][2]
    if not (a.stop < entry < a.target):
        raise SystemExit("need stop < entry < target")
    # per-bar moves relative to previous close: (high/prev, low/prev, close/prev)
    moves = [(h / bars[i - 1][2], l / bars[i - 1][2], c / bars[i - 1][2]) for i, (h, l, c) in enumerate(bars) if i > 0]
    if a.demean:  # divide out the average log return so the paths have no trend
        mu = math.exp(sum(math.log(c) for _, _, c in moves) / len(moves))
        moves = [(h / mu, l / mu, c / mu) for h, l, c in moves]
    block, n_bars = 12, int(a.hours * 12)
    rng = random.Random(a.seed)
    risk = entry * (1 + a.fee) - a.stop * (1 - a.slip) * (1 - a.fee)
    res = {"target": 0, "stop": 0, "time": 0}; rs = []; closes = []
    for _ in range(a.paths):
        px = entry; out = None; k = 0
        while k < n_bars and out is None:
            s = rng.randrange(0, len(moves) - block)
            for hm, lm, cm in moves[s:s + block]:
                if k >= n_bars: break
                lo, hi = px * lm, px * hm
                if lo <= a.stop: out = ("stop", a.stop * (1 - a.slip)); break
                if hi >= a.target: out = ("target", a.target); break
                px *= cm; k += 1
        if out is None: out = ("time", px * (1 - a.slip))
        res[out[0]] += 1
        rs.append((out[1] * (1 - a.fee) - entry * (1 + a.fee)) / risk); closes.append(out[1])
    n = a.paths; mean = sum(rs) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in rs) / (n - 1))
    rr = (a.target - entry) / (entry - a.stop)
    print(f"{a.symbol}  entry {entry:g}  stop {a.stop:g} ({(a.stop/entry-1)*100:+.2f}%)  target {a.target:g} "
          f"({(a.target/entry-1)*100:+.2f}%)  R:R {rr:.2f}  horizon {a.hours:g}h  lookback {a.days}d{' demeaned' if a.demean else ''}, {n} paths")
    print(f"  target first {res['target']/n:6.1%}   stop first {res['stop']/n:6.1%}   neither by time {res['time']/n:6.1%}")
    print(f"  average result {mean:+.3f}R (±{1.96*sd/math.sqrt(n):.3f})  = {mean*a.risk_sar:+.2f} SAR at {a.risk_sar:g} SAR risk")
    fees_r = (entry * a.fee * 2) / risk
    print(f"  round-trip fees alone cost {fees_r:.2f}R per trade")
    verdict = ("NEGATIVE edge after costs — skip" if mean < 0 else
               "coin flip after costs — no edge" if mean < 0.05 else "positive in simulation — still needs a tested strategy")
    print("  verdict:", verdict)


if __name__ == "__main__":
    main()
