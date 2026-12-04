"""Run the dev/eval study.

Protocol (fixed BEFORE looking at eval results):
- Decision timeframe: 4h. Daily trend filter from closed daily bars.
- DEV  = 2020-01-01 .. 2023-12-31 (rules and parameters selected here only).
- EVAL = 2024-01-01 .. data end (touched once, for the selected parameter set only).
- Selection: per strategy, the grid point with the best DEV expectancy (R) among those with >= 30 DEV trades.
- Portfolio: BTCUSDT + ETHUSDT, one open position at a time.
- Base costs: 0.10% fee/side + 0.02% slippage. Stress: 0.20% fee/side + 0.05% slippage.
- Eligible for live only if EVAL expectancy > 0 at base AND stress costs, with >= 30 EVAL trades.
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from engine import load_1h, Frame, Costs, simulate, one_position, metrics, H
from strategies import GRIDS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYMS = ["BTCUSDT", "ETHUSDT"]
TF = 4 * H
DEV = (1577836800000, 1704067200000)   # 2020-01-01 .. 2024-01-01
EVAL = (1704067200000, 10 ** 14)       # 2024-01-01 .. end
BASE, STRESS = Costs(0.001, 0.0002), Costs(0.002, 0.0005)


def run(fn, params, frames, costs, span):
    tr = []
    for s, fr in frames.items():
        tr += simulate(fr, s, fn(fr, **params), costs, *span)
    return one_position(tr)


def fmt(m):
    if not m.get("n"): return "n=0"
    return (f"n={m['n']:4d} win={m['win']*100:5.1f}% avgW={m['avg_win']:+.2f}R avgL={m['avg_loss']:+.2f}R "
            f"E={m['exp_r']:+.3f}R t={m['t_stat']:+.2f} total={m['total_r']:+.1f}R maxDD={m['max_dd_r']:.1f}R streak={m['max_loss_streak']}")


def frames_load():
    return {s: Frame(load_1h(os.path.join(ROOT, "data", f"{s}_1h.csv")), TF) for s in SYMS}


def main():
    frames = frames_load()
    report = {}
    for name, (fn, grid) in GRIDS.items():
        best = None
        for p in grid:
            m = metrics(run(fn, p, frames, BASE, DEV))
            if m.get("n", 0) >= 30 and (best is None or m["exp_r"] > best[1]["exp_r"]):
                best = (p, m)
        print(f"\n=== {name}  (grid {len(grid)})")
        if best is None:
            print("  no grid point with >= 30 DEV trades"); report[name] = dict(verdict="insufficient sample"); continue
        p, mdev = best
        ev = run(fn, p, frames, BASE, EVAL)
        mev, mst = metrics(ev), metrics(run(fn, p, frames, STRESS, EVAL))
        by_year = {}
        for t in ev:
            y = time.gmtime(t.entry_t / 1000).tm_year; by_year.setdefault(y, []).append(t)
        ok = mev.get("n", 0) >= 30 and mev["exp_r"] > 0 and mst.get("exp_r", -1) > 0
        verdict = "ELIGIBLE" if ok else ("insufficient sample" if mev.get("n", 0) < 30 else "NOT eligible")
        print(f"  params      {p}")
        print(f"  DEV  base   {fmt(mdev)}")
        print(f"  EVAL base   {fmt(mev)}")
        print(f"  EVAL stress {fmt(mst)}")
        for y, ts in sorted(by_year.items()):
            print(f"    {y}: {fmt(metrics(ts))}")
        print(f"  verdict: {verdict}")
        report[name] = dict(params=p, dev=mdev, eval=mev, eval_stress=mst, verdict=verdict,
                            eval_by_year={y: metrics(ts) for y, ts in by_year.items()})
    with open(os.path.join(ROOT, "backtest", "results.json"), "w") as f:
        json.dump(report, f, indent=1, default=str)


if __name__ == "__main__":
    main()
