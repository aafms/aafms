"""Download closed klines from Binance public data API into data/{SYMBOL}_{interval}.csv (incremental).
Usage: fetch_klines.py [--interval 1h|15m|5m] [--start YYYY-MM-DD] SYMBOL ..."""
import csv, json, os, sys, time, urllib.request
B = "https://data-api.binance.vision/api/v3/klines"
START_MS = 1577836800000  # 2020-01-01 UTC
H = 3600_000
STEP = {"1h": H, "15m": 900_000, "5m": 300_000, "4h": 4 * H, "1d": 24 * H}

def fetch(symbol, start, interval="1h"):
    url = f"{B}?symbol={symbol}&interval={interval}&startTime={start}&limit=1000"
    for i in range(5):
        try:
            return json.load(urllib.request.urlopen(url, timeout=30))
        except Exception as e:
            time.sleep(2 ** i)
    raise RuntimeError(f"failed {url}")

def main(symbol, out_dir="data", interval="1h", start_ms=START_MS):
    path = os.path.join(out_dir, f"{symbol}_{interval}.csv")
    rows = []
    if os.path.exists(path):
        with open(path) as f:
            rows = list(csv.reader(f))[1:]
    start = int(rows[-1][0]) + STEP[interval] if rows else start_ms
    now = int(time.time() * 1000)
    while True:
        k = fetch(symbol, start, interval)
        k = [x for x in k if x[6] < now]  # closed candles only
        if not k:
            break
        rows += [[x[0], x[1], x[2], x[3], x[4], x[5]] for x in k]
        start = k[-1][0] + STEP[interval]
        if len(k) < 1000:
            break
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["open_time", "open", "high", "low", "close", "volume"]); w.writerows(rows)
    print(symbol, len(rows), "bars, last open_time", time.strftime("%Y-%m-%d %H:%M", time.gmtime(int(rows[-1][0]) / 1000)), "UTC")

if __name__ == "__main__":
    import argparse, calendar
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", default="1h", choices=sorted(STEP))
    ap.add_argument("--start", default="2020-01-01")
    ap.add_argument("symbols", nargs="*", default=["BTCUSDT", "ETHUSDT"])
    a = ap.parse_args()
    st = calendar.timegm(time.strptime(a.start, "%Y-%m-%d")) * 1000
    for s in a.symbols:
        main(s, interval=a.interval, start_ms=st)
