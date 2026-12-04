"""Diagnostic only (NOT used for selection): DEV and EVAL expectancy for every grid point."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from run import GRIDS, run, frames_load, BASE, DEV, EVAL
from engine import metrics
fr = frames_load()
for name in sys.argv[1:]:
    fn, grid = GRIDS[name]; pos = 0
    print("==", name)
    for p in grid:
        d, e = metrics(run(fn, p, fr, BASE, DEV)), metrics(run(fn, p, fr, BASE, EVAL))
        pos += e.get("exp_r", -1) > 0
        print(f"  {str(p):60s} DEV n={d.get('n',0):3d} E={d.get('exp_r',0):+.2f}R | EVAL n={e.get('n',0):3d} E={e.get('exp_r',0):+.2f}R maxDD={e.get('max_dd_r',0):.1f}R")
    print(f"  EVAL positive: {pos}/{len(grid)}")
