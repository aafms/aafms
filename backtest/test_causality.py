"""Signals up to bar k must be identical whether or not future data exists."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from engine import load_1h, Frame, H
from strategies import GRIDS
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
bars = load_1h(os.path.join(ROOT, "data", "BTCUSDT_1h.csv"))
full = Frame(bars, 4 * H)
for cut in (25000, 41000):
    part = Frame(bars[:cut], 4 * H)
    k = len(part.t) - 1
    for name, (fn, grid) in GRIDS.items():
        p = grid[0]
        a = [(i, {kk: v for kk, v in pl.items() if kk != "trail"}) for i, pl in fn(full, **p) if i < k]
        b = [(i, {kk: v for kk, v in pl.items() if kk != "trail"}) for i, pl in fn(part, **p) if i < k]
        assert a == b, (name, cut)
        print("ok", name, "cut", cut, "signals", len(b))
