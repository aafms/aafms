"""Out-of-sample test of S2-breakout v1 on coins it was NOT tuned on.

Parameters are frozen from the BTC/ETH dev period (docs/STRATEGIES.md). Nothing is re-tuned here.
Each coin is tested on its full available history (needs >= 400 daily bars for the EMA200 filter).
Slippage per coin = max(base slippage, half the current quoted spread) to reflect thinner books.
Reports per coin, pooled, and split into DEV-era (<2024) and EVAL-era (>=2024) trades.
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from engine import load_1h, Frame, Costs, simulate, metrics, H
from strategies import s2_breakout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = dict(n=40, vol_mult=1.5, k=2.0, t_r=3.0)
SPLIT = 1704067200000  # 2024-01-01


def main(symbols):
    uni = {r["symbol"]: r for r in json.load(open(os.path.join(ROOT, "data", "universe.json")))["rows"]}
    allt, rows = [], []
    for s in symbols:
        path = os.path.join(ROOT, "data", f"{s}_1h.csv")
        if not os.path.exists(path): continue
        bars = load_1h(path)
        if len(bars) < 400 * 24:
            rows.append((s, None, f"history too short ({len(bars)//24} days)")); continue
        slip = max(0.0002, uni.get(s, {}).get("spread_bps", 0) / 2 / 1e4)
        for label, c in (("base", Costs(0.001, slip)), ("stress", Costs(0.002, slip * 2.5))):
            fr = Frame(bars, 4 * H)
            tr = simulate(fr, s, s2_breakout(fr, **P), c, 0, 10 ** 14)
            if label == "base": allt += tr; base = metrics(tr)
            else: stress = metrics(tr)
        first = time.strftime("%Y-%m", time.gmtime(bars[0][0] / 1000))
        rows.append((s, (base, stress, first, slip), ""))
    print(f"{'coin':10s} {'since':7s} {'n':>4s} {'win':>6s} {'E(base)':>8s} {'E(stress)':>9s} {'t':>6s} {'maxDD':>6s}")
    for s, v, note in sorted(rows, key=lambda x: -(x[1][0].get('exp_r', -9) if x[1] else -99)):
        if v is None: print(f"{s:10s} -- {note}"); continue
        b, st, first, slip = v
        if not b.get("n"): print(f"{s:10s} {first} no trades"); continue
        print(f"{s:10s} {first:7s} {b['n']:4d} {b['win']*100:5.1f}% {b['exp_r']:+8.3f} {st.get('exp_r', 0):+9.3f} {b['t_stat']:+6.2f} {b['max_dd_r']:6.1f}")
    pos = sum(1 for _, v, _ in rows if v and v[0].get("n") and v[0]["exp_r"] > 0)
    tested = sum(1 for _, v, _ in rows if v and v[0].get("n"))
    print(f"\ncoins with positive expectancy: {pos}/{tested}")
    print("POOLED all trades      :", fmt(metrics(allt)))
    print("POOLED trades < 2024   :", fmt(metrics([t for t in allt if t.entry_t < SPLIT])))
    print("POOLED trades >= 2024  :", fmt(metrics([t for t in allt if t.entry_t >= SPLIT])))


def fmt(m):
    if not m.get("n"): return "n=0"
    return f"n={m['n']} win={m['win']*100:.1f}% E={m['exp_r']:+.3f}R t={m['t_stat']:+.2f} total={m['total_r']:+.1f}R"


if __name__ == "__main__":
    main(sys.argv[1:])
