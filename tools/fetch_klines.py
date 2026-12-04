"""Download closed 1h klines from Binance public data API into data/{SYMBOL}_1h.csv (incremental)."""
import csv, json, os, sys, time, urllib.request
B = "https://data-api.binance.vision/api/v3/klines"
START_MS = 1577836800000  # 2020-01-01 UTC
H = 3600_000

def fetch(symbol, start):
    url = f"{B}?symbol={symbol}&interval=1h&startTime={start}&limit=1000"
    for i in range(5):
        try:
            return json.load(urllib.request.urlopen(url, timeout=30))
        except Exception as e:
            time.sleep(2 ** i)
    raise RuntimeError(f"failed {url}")

def main(symbol, out_dir="data"):
    path = os.path.join(out_dir, f"{symbol}_1h.csv")
    rows = []
    if os.path.exists(path):
        with open(path) as f:
            rows = list(csv.reader(f))[1:]
    start = int(rows[-1][0]) + H if rows else START_MS
    now = int(time.time() * 1000)
    while True:
        k = fetch(symbol, start)
        k = [x for x in k if x[6] < now]  # closed candles only
        if not k:
            break
        rows += [[x[0], x[1], x[2], x[3], x[4], x[5]] for x in k]
        start = k[-1][0] + H
        if len(k) < 1000:
            break
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["open_time", "open", "high", "low", "close", "volume"]); w.writerows(rows)
    print(symbol, len(rows), "bars, last open_time", time.strftime("%Y-%m-%d %H:%M", time.gmtime(int(rows[-1][0]) / 1000)), "UTC")

if __name__ == "__main__":
    for s in sys.argv[1:] or ["BTCUSDT", "ETHUSDT"]:
        main(s)
