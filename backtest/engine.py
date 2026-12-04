"""Deterministic backtest engine for long-only spot strategies.

Rules enforced here (see .claude/agents/quant-researcher.md):
- Signals use CLOSED bars only. A signal on bar t is filled at the OPEN of bar t+1 (+ slippage).
- Higher-timeframe (daily) features are joined using only daily bars whose close time <= the decision time.
- Stop/target are checked intrabar on the decision timeframe; if both are touched in the same bar,
  the STOP is assumed to fill first. A gap below the stop fills at the bar open.
- Costs: fee per side on notional; slippage on market fills (entry, stop, time/trailing exits).
  Target exits are modelled as resting limit orders (fee, no slippage).
- R = net PnL / planned risk, where planned risk already includes fees and slippage at the stop.
"""
import csv
import math
from dataclasses import dataclass, field

H = 3600_000
DAY = 24 * H


# ---------------------------------------------------------------- data
def load_1h(path):
    with open(path) as f:
        r = csv.reader(f)
        next(r)
        return [(int(a), float(b), float(c), float(d), float(e), float(v)) for a, b, c, d, e, v in r]


def resample(bars, ms):
    """Aggregate 1h bars into UTC-aligned bars of `ms` length. Drops incomplete trailing bucket."""
    out, cur = [], None
    for t, o, h, l, c, v in bars:
        b = t - t % ms
        if cur is None or cur[0] != b:
            if cur is not None:
                out.append(cur)
            cur = [b, o, h, l, c, v, 1]
        else:
            cur[2] = max(cur[2], h); cur[3] = min(cur[3], l); cur[4] = c; cur[5] += v; cur[6] += 1
    if cur is not None:
        out.append(cur)
    need = ms // H
    # keep only complete buckets (all hourly bars present) -> tuples (open_time, o,h,l,c,v)
    return [tuple(x[:6]) for x in out if x[6] == need]


# ---------------------------------------------------------------- indicators (causal)
def ema(x, n):
    k = 2 / (n + 1); out = []; e = None
    for v in x:
        e = v if e is None else v * k + e * (1 - k)
        out.append(e)
    return out


def sma(x, n):
    out, s = [], 0.0
    for i, v in enumerate(x):
        s += v
        if i >= n: s -= x[i - n]
        out.append(s / n if i >= n - 1 else math.nan)
    return out


def stdev(x, n):
    out = []
    for i in range(len(x)):
        if i < n - 1: out.append(math.nan); continue
        w = x[i - n + 1:i + 1]; m = sum(w) / n
        out.append(math.sqrt(sum((a - m) ** 2 for a in w) / n))
    return out


def atr(h, l, c, n=14):
    out = []; a = None
    for i in range(len(c)):
        tr = h[i] - l[i] if i == 0 else max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
        a = tr if a is None else (a * (n - 1) + tr) / n
        out.append(a if i >= n else math.nan)
    return out


def rsi(c, n=14):
    out = [math.nan]; ag = al = None
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]; g = max(d, 0); lo = max(-d, 0)
        if ag is None: ag, al = g, lo
        else: ag = (ag * (n - 1) + g) / n; al = (al * (n - 1) + lo) / n
        out.append(math.nan if i < n else (100 if al == 0 else 100 - 100 / (1 + ag / al)))
    return out


def adx(h, l, c, n=14):
    out = [math.nan]; trs = pdm = ndm = None; ad = None
    for i in range(1, len(c)):
        up = h[i] - h[i - 1]; dn = l[i - 1] - l[i]
        p = up if up > dn and up > 0 else 0; m = dn if dn > up and dn > 0 else 0
        tr = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
        if trs is None: trs, pdm, ndm = tr, p, m
        else: trs = trs - trs / n + tr; pdm = pdm - pdm / n + p; ndm = ndm - ndm / n + m
        pdi = 100 * pdm / trs if trs else 0; ndi = 100 * ndm / trs if trs else 0
        dx = 100 * abs(pdi - ndi) / (pdi + ndi) if pdi + ndi else 0
        ad = dx if ad is None else (ad * (n - 1) + dx) / n
        out.append(ad if i >= 2 * n else math.nan)
    return out


def rolling_max(x, n):  # max of the PREVIOUS n values (excludes current bar)
    return [max(x[i - n:i]) if i >= n else math.nan for i in range(len(x))]


def rolling_min(x, n):
    return [min(x[i - n:i]) if i >= n else math.nan for i in range(len(x))]


# ---------------------------------------------------------------- frame
class Frame:
    """Decision-timeframe bars plus causally-aligned daily features."""

    def __init__(self, bars_1h, tf_ms):
        b = resample(bars_1h, tf_ms)
        self.tf = tf_ms
        self.t = [x[0] for x in b]; self.o = [x[1] for x in b]; self.h = [x[2] for x in b]
        self.l = [x[3] for x in b]; self.c = [x[4] for x in b]; self.v = [x[5] for x in b]
        d = resample(bars_1h, DAY)
        dc = [x[4] for x in d]
        d_e50, d_e200 = ema(dc, 50), ema(dc, 200)
        # align: for decision bar i (closes at t+tf), use last daily bar with close_time <= that
        self.d_close = []; self.d_e50 = []; self.d_e200 = []; self.d_ok = []
        j = -1
        for ti in self.t:
            close_i = ti + tf_ms
            while j + 1 < len(d) and d[j + 1][0] + DAY <= close_i:
                j += 1
            ok = j >= 200
            self.d_ok.append(ok)
            self.d_close.append(dc[j] if j >= 0 else math.nan)
            self.d_e50.append(d_e50[j] if j >= 0 else math.nan)
            self.d_e200.append(d_e200[j] if j >= 0 else math.nan)


# ---------------------------------------------------------------- simulation
@dataclass
class Costs:
    fee: float = 0.001   # per side
    slip: float = 0.0002  # market fills


@dataclass
class Trade:
    symbol: str
    entry_t: int
    exit_t: int
    entry: float
    exit: float
    stop: float
    r: float
    reason: str


def simulate(fr: Frame, symbol, signals, costs: Costs, start_ms, end_ms):
    """signals: list of (i, stop_dist_fn, plan) where plan dict has keys:
       'stop' (price), 'target' (price or None), 'max_bars', optional 'trail' callable(j)->bool exit-on-close.
    Signal on bar i -> entry at open of i+1. One position at a time per symbol."""
    trades = []; busy_until = -1
    f, s = costs.fee, costs.slip
    for i, plan in signals:
        if i + 1 >= len(fr.t) or i < busy_until: continue
        if not (start_ms <= fr.t[i + 1] < end_ms): continue
        e_raw = fr.o[i + 1]
        stop = plan["stop"]; target = plan.get("target")
        if stop >= e_raw: continue  # gapped through stop before entry: skip
        if target is not None and target <= e_raw: continue  # target already reached: opportunity gone
        entry = e_raw * (1 + s)
        risk = entry * (1 + f) - stop * (1 - s) * (1 - f)
        exit_px = None; reason = None; j = i + 1
        last = min(len(fr.t) - 1, i + 1 + plan["max_bars"])
        while j <= last:
            o, h, l, c = fr.o[j], fr.h[j], fr.l[j], fr.c[j]
            if j > i + 1 and o <= stop:  # gap below stop at open
                exit_px = o * (1 - s); reason = "gap"; break
            if l <= stop:
                exit_px = stop * (1 - s); reason = "stop"; break
            if target is not None and h >= target:
                exit_px = target; reason = "target"; break
            if plan.get("trail") and plan["trail"](j):
                if j + 1 < len(fr.t):
                    exit_px = fr.o[j + 1] * (1 - s); reason = "trail"; j += 1
                else:
                    exit_px = c * (1 - s); reason = "trail"
                break
            if j == last:
                exit_px = (fr.o[j + 1] if j + 1 < len(fr.t) else c) * (1 - s); reason = "time"; j = min(j + 1, len(fr.t) - 1); break
            j += 1
        if exit_px is None:
            continue
        pnl = exit_px * (1 - f) - entry * (1 + f)
        trades.append(Trade(symbol, fr.t[i + 1], fr.t[j] + fr.tf, entry, exit_px, stop, pnl / risk, reason))
        busy_until = j + 1
    return trades


def one_position(trades):
    """Portfolio rule: one open position at a time across all symbols (first come, first served)."""
    out, free_at = [], -1
    for t in sorted(trades, key=lambda x: (x.entry_t, x.symbol)):
        if t.entry_t >= free_at:
            out.append(t); free_at = t.exit_t
    return out


def metrics(trades):
    n = len(trades)
    if n == 0:
        return dict(n=0)
    rs = [t.r for t in trades]
    wins = [r for r in rs if r > 0]; losses = [r for r in rs if r <= 0]
    eq = peak = mdd = 0.0; streak = mstreak = 0
    for r in rs:
        eq += r; peak = max(peak, eq); mdd = max(mdd, peak - eq)
        streak = streak + 1 if r <= 0 else 0; mstreak = max(mstreak, streak)
    mean = sum(rs) / n
    sd = math.sqrt(sum((r - mean) ** 2 for r in rs) / (n - 1)) if n > 1 else math.nan
    return dict(n=n, win=len(wins) / n, avg_win=sum(wins) / len(wins) if wins else 0,
                avg_loss=sum(losses) / len(losses) if losses else 0, exp_r=mean,
                t_stat=mean / (sd / math.sqrt(n)) if n > 1 and sd > 0 else math.nan,
                total_r=sum(rs), max_dd_r=mdd, max_loss_streak=mstreak)
