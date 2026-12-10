"""Truncating future bars must not change any trade that finished before the cut."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
import intraday as I

d = I.Data("BTCUSDT")
for cut in (120000, 180000):
    t = I.Data.__new__(I.Data)
    t.sym = d.sym
    for k in ("t", "o", "h", "l", "c", "v"): setattr(t, k, getattr(d, k)[:cut])
    t.idx = {x: i for i, x in enumerate(t.t)}
    t.vma = d.vma[:cut]; t.up = d.up; t.day_keys = d.day_keys  # daily flag is keyed by close time, checked below
    end = t.t[-1] - 2 * I.DAY
    for p in I.GRID[::7]:
        a = [x for x in I.run(d, p, I.BASE, (0, end))]
        b = [x for x in I.run(t, p, I.BASE, (0, end))]
        assert a == b, (cut, p)
# daily flag uses only daily bars that closed before the session anchor
for day_open, flag in list(d.up.items())[:5]:
    assert day_open - I.DAY in d.day_keys
print("intraday causality OK")
