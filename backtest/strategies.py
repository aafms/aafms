"""Candidate strategies. Each returns signals [(i, plan)] for a Frame given params.
All conditions use values at bar i (closed). Entry happens at open of i+1 (engine)."""
import math
from engine import ema, atr, rsi, adx, sma, stdev, rolling_max, rolling_min


def daily_uptrend(fr, i):
    return fr.d_ok[i] and fr.d_close[i] > fr.d_e200[i] and fr.d_e50[i] > fr.d_e200[i]


def _cache(fr):
    if not hasattr(fr, "_ind"):
        fr._ind = dict(atr=atr(fr.h, fr.l, fr.c, 14), rsi=rsi(fr.c, 14), e50=ema(fr.c, 50), e200=ema(fr.c, 200),
                       adx=adx(fr.h, fr.l, fr.c, 14), bbm=sma(fr.c, 20), bbs=stdev(fr.c, 20), vma=sma(fr.v, 20))
    return fr._ind


def s1_pullback(fr, rsi_lo=40, k=1.5, t_r=2.0, max_bars=30):
    """Trend continuation after pullback: daily uptrend, 4h close>EMA200, RSI dipped below rsi_lo
    within last 3 bars and crosses back above it now. Stop k*ATR, target t_r * risk."""
    x = _cache(fr); out = []
    for i in range(205, len(fr.c)):
        a = x["atr"][i]
        if math.isnan(a) or not daily_uptrend(fr, i) or fr.c[i] <= x["e200"][i]: continue
        if x["rsi"][i] > rsi_lo and min(x["rsi"][i - 3:i]) < rsi_lo:
            stop = fr.c[i] - k * a
            out.append((i, dict(stop=stop, target=fr.c[i] + t_r * k * a, max_bars=max_bars)))
    return out


def s2_breakout(fr, n=20, vol_mult=1.5, k=2.0, t_r=3.0, max_bars=30):
    """Breakout: daily uptrend, close above prior n-bar high on relative volume >= vol_mult."""
    x = _cache(fr); hh = rolling_max(fr.h, n); out = []
    for i in range(205, len(fr.c)):
        a = x["atr"][i]
        if math.isnan(a) or math.isnan(hh[i]) or not daily_uptrend(fr, i): continue
        if fr.c[i] > hh[i] and fr.v[i] >= vol_mult * x["vma"][i - 1]:
            out.append((i, dict(stop=fr.c[i] - k * a, target=fr.c[i] + t_r * k * a, max_bars=max_bars)))
    return out


def s3_range_reversion(fr, adx_max=20, k=1.5, max_bars=20):
    """Range mean reversion: ADX<adx_max, previous close below lower BB(20,2), current close back inside.
    Target = middle band at signal time; skipped if reward < 1R."""
    x = _cache(fr); out = []
    for i in range(205, len(fr.c)):
        a = x["atr"][i]; m = x["bbm"][i]; sd = x["bbs"][i]
        if math.isnan(a) or math.isnan(sd) or x["adx"][i] >= adx_max: continue
        lo_prev = x["bbm"][i - 1] - 2 * x["bbs"][i - 1]; lo = m - 2 * sd
        if fr.c[i - 1] < lo_prev and fr.c[i] > lo:
            stop = fr.c[i] - k * a
            if m - fr.c[i] < (fr.c[i] - stop): continue
            out.append((i, dict(stop=stop, target=m, max_bars=max_bars)))
    return out


def s4_donchian_trend(fr, n_entry=55, n_exit=20, k=2.0, max_bars=400):
    """Classic trend following: daily uptrend, close above prior n_entry-bar high.
    Exit on close below prior n_exit-bar low (trailing), initial stop k*ATR, no fixed target."""
    x = _cache(fr); hh = rolling_max(fr.h, n_entry); ll = rolling_min(fr.l, n_exit); out = []
    trail = lambda j: (not math.isnan(ll[j])) and fr.c[j] < ll[j]
    for i in range(205, len(fr.c)):
        a = x["atr"][i]
        if math.isnan(a) or math.isnan(hh[i]) or not daily_uptrend(fr, i): continue
        if fr.c[i] > hh[i]:
            out.append((i, dict(stop=fr.c[i] - k * a, target=None, max_bars=max_bars, trail=trail)))
    return out


GRIDS = {
    "S1_pullback": (s1_pullback, [dict(rsi_lo=r, k=k, t_r=t) for r in (35, 40, 45) for k in (1.5, 2.0) for t in (1.5, 2.0, 3.0)]),
    "S2_breakout": (s2_breakout, [dict(n=n, vol_mult=v, k=k, t_r=t) for n in (20, 40) for v in (1.5, 2.0) for k in (1.5, 2.0, 3.0) for t in (2.0, 3.0)]),
    "S3_range_reversion": (s3_range_reversion, [dict(adx_max=a, k=k) for a in (20, 25) for k in (1.0, 1.5, 2.0)]),
    "S4_donchian_trend": (s4_donchian_trend, [dict(n_entry=ne, n_exit=nx, k=k) for ne in (55, 110) for nx in (20, 40) for k in (2.0, 3.0)]),
}
