"""Crypto day-trading study: Opening-Range Breakout (ORB) on 15m Binance bars, flat by session end.

Adapted from the ideas in the day-trader-skill pack (trader-entry / trader-exit), rewritten for 24/7 crypto:
- A "session" starts at an anchor: UTC 00:00 (= 03:00 Riyadh) or the New York stock open 09:30 ET
  (13:30 or 14:30 UTC depending on US daylight time), when crypto volume picks up.
- Opening range (OR) = the first `or_bars` 15m bars after the anchor.
- Entry: first 15m bar that CLOSES above the OR high within `entry_h` hours, optional relative-volume check,
  optional daily-uptrend filter (closed daily bars). Fill at next bar open + slippage. Long only, spot.
- Stop: OR midpoint or OR low. Target: t_r x risk. Flat at anchor + `flat_h` hours. One trade per session.
- Conservative intrabar order: stop before target. Gap through stop fills at the open.

Protocol (fixed before looking at EVAL): DEV 2021-01-01..2023-12-31 selects one grid point
(best DEV expectancy with >= 100 trades), EVAL 2024-01-01..end is run once for it.
"""
import csv, itertools, math, os, sys, time
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
from engine import ema, metrics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M15 = 900_000
DAY = 86_400_000
NY = ZoneInfo("America/New_York")
DEV = (1609459200000, 1704067200000)
EVAL = (1704067200000, 10 ** 14)
BASE = dict(fee=0.001, slip=0.0001)
STRESS = dict(fee=0.0015, slip=0.0003)
MIN_STOP = 0.0025  # skip setups whose stop is closer than 0.25%: costs would dominate


def load(sym):
    with open(os.path.join(ROOT, "data", f"{sym}_15m.csv")) as f:
        r = csv.reader(f); next(r)
        rows = [(int(a), float(b), float(c), float(d), float(e), float(v)) for a, b, c, d, e, v in r]
    return rows


class Data:
    def __init__(self, sym):
        b = load(sym)
        self.sym = sym
        self.t = [x[0] for x in b]; self.o = [x[1] for x in b]; self.h = [x[2] for x in b]
        self.l = [x[3] for x in b]; self.c = [x[4] for x in b]; self.v = [x[5] for x in b]
        self.idx = {t: i for i, t in enumerate(self.t)}
        # complete UTC daily bars from 15m
        days = {}
        for t, c in zip(self.t, self.c):
            d = t - t % DAY
            n, _ = days.get(d, (0, None)); days[d] = (n + 1, c)
        dk = sorted(k for k, (n, _) in days.items() if n == 96)
        dc = [days[k][1] for k in dk]
        e50, e200 = ema(dc, 50), ema(dc, 200)
        self.day_keys = dk
        self.up = {dk[i] + DAY: (i >= 200 and dc[i] > e200[i] and e50[i] > e200[i]) for i in range(len(dk))}
        # rolling mean volume of previous 20 bars
        self.vma = [math.nan] * len(self.v); s = 0.0
        for i, x in enumerate(self.v):
            if i >= 20: self.vma[i] = s / 20
            s += x
            if i >= 20: s -= self.v[i - 20]

    def uptrend_at(self, t):
        """Daily-uptrend flag from the last daily bar CLOSED at or before t."""
        d = t - t % DAY  # today's open = yesterday's close time
        return self.up.get(d, False)


def anchors(data, kind):
    start, end = data.t[0], data.t[-1]
    day = start - start % DAY
    while day <= end:
        if kind == "utc0":
            yield day
        else:
            dt = datetime.fromtimestamp(day / 1000, tz=timezone.utc).date()
            if dt.weekday() < 5:  # NY open only on weekdays
                ny = datetime(dt.year, dt.month, dt.day, 9, 30, tzinfo=NY)
                yield int(ny.astimezone(timezone.utc).timestamp() * 1000)
        day += DAY


def run(data, p, costs, span):
    fee, slip = costs["fee"], costs["slip"]
    out = []
    for a in anchors(data, p["anchor"]):
        if not (span[0] <= a < span[1]): continue
        i0 = data.idx.get(a)
        if i0 is None or i0 + p["or_bars"] + 2 >= len(data.t): continue
        orb = range(i0, i0 + p["or_bars"])
        if any(data.t[i] != a + (i - i0) * M15 for i in orb): continue  # gap in data
        hi = max(data.h[i] for i in orb); lo = min(data.l[i] for i in orb)
        if p["trend"] and not data.uptrend_at(a): continue
        stop = (hi + lo) / 2 if p["stop"] == "mid" else lo
        last_entry = a + int(p["entry_h"] * 3_600_000); flat = a + int(p["flat_h"] * 3_600_000)
        j = i0 + p["or_bars"]
        while j + 1 < len(data.t) and data.t[j] < last_entry:
            vm_ok = p["vm"] == 0 or (not math.isnan(data.vma[j]) and data.v[j] >= p["vm"] * data.vma[j])
            if data.c[j] > hi and vm_ok:
                break
            j += 1
        else:
            continue
        if data.t[j] >= last_entry: continue
        k = j + 1  # entry bar
        e_raw = data.o[k]
        if e_raw <= stop or (e_raw - stop) / e_raw < MIN_STOP: continue
        entry = e_raw * (1 + slip)
        risk = entry * (1 + fee) - stop * (1 - slip) * (1 - fee)
        target = e_raw + p["t_r"] * (e_raw - stop)
        exit_px = None; m = k
        while m < len(data.t):
            if data.t[m] >= flat:
                exit_px = data.o[m] * (1 - slip); reason = "flat"; break
            if m > k and data.o[m] <= stop:
                exit_px = data.o[m] * (1 - slip); reason = "gap"; break
            if data.l[m] <= stop:
                exit_px = stop * (1 - slip); reason = "stop"; break
            if data.h[m] >= target:
                exit_px = target; reason = "target"; break
            m += 1
        if exit_px is None: continue
        pnl = exit_px * (1 - fee) - entry * (1 + fee)
        out.append(dict(sym=data.sym, t=data.t[k], r=pnl / risk, reason=reason, stop_pct=(e_raw - stop) / e_raw))
    return out


class T:  # adapter for engine.metrics
    def __init__(self, d): self.r = d["r"]; self.entry_t = d["t"]


GRID = [dict(anchor=a, or_bars=ob, stop=s, t_r=tr, trend=tf, vm=vm, entry_h=eh, flat_h=fh)
        for a in ("utc0", "ny_open") for ob in (2, 4) for s in ("mid", "low") for tr in (1.5, 2.0, 3.0)
        for tf in (False, True) for vm in (0, 1.5) for eh, fh in ((4, 8),)]


def pooled(datas, p, costs, span):
    tr = []
    for d in datas: tr += run(d, p, costs, span)
    return tr


def fmt(m):
    if not m.get("n"): return "n=0"
    return (f"n={m['n']:4d} win={m['win']*100:5.1f}% E={m['exp_r']:+.3f}R t={m['t_stat']:+.2f} "
            f"total={m['total_r']:+.1f}R maxDD={m['max_dd_r']:.1f}R streak={m['max_loss_streak']}")


def main(syms=("BTCUSDT", "ETHUSDT")):
    datas = [Data(s) for s in syms]
    best = None; dev_pos = 0
    for p in GRID:
        m = metrics([T(x) for x in pooled(datas, p, BASE, DEV)])
        if m.get("n", 0) >= 100:
            dev_pos += m["exp_r"] > 0
            if best is None or m["exp_r"] > best[1]["exp_r"]: best = (p, m)
    print(f"grid {len(GRID)} points; DEV-positive (n>=100): {dev_pos}")
    if best is None:
        print("no grid point with >= 100 DEV trades"); return
    p, md = best
    ev = pooled(datas, p, BASE, EVAL)
    me, ms = metrics([T(x) for x in ev]), metrics([T(x) for x in pooled(datas, p, STRESS, EVAL)])
    print("selected:", p)
    print("DEV  base  ", fmt(md)); print("EVAL base  ", fmt(me)); print("EVAL stress", fmt(ms))
    if ev:
        sp = sorted(x["stop_pct"] for x in ev); print(f"median stop distance {sp[len(sp)//2]*100:.2f}%  "
              f"-> round-trip fees = {0.2/ (sp[len(sp)//2]*100):.2f}R per trade")
        by = {}
        for x in ev: by.setdefault(x["reason"], []).append(x["r"])
        print("exits:", {k: (len(v), round(sum(v) / len(v), 2)) for k, v in by.items()})
    ok = me.get("n", 0) >= 30 and me["exp_r"] > 0 and ms.get("exp_r", -1) > 0
    print("verdict:", "ELIGIBLE" if ok else "NOT eligible")
    # diagnostic only: how many grid points are positive on EVAL
    pos = sum(1 for q in GRID if (lambda m: m.get("n", 0) >= 30 and m["exp_r"] > 0)(metrics([T(x) for x in pooled(datas, q, BASE, EVAL)])))
    print(f"diagnostic: EVAL-positive grid points {pos}/{len(GRID)}")


if __name__ == "__main__":
    main(tuple(sys.argv[1:]) or ("BTCUSDT", "ETHUSDT"))
