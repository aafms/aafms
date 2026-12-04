"""Snapshot of the whole Binance Spot USDT universe: status, liquidity, spread, 24h stats.
Writes data/universe.json. Public data only (data-api.binance.vision)."""
import json, urllib.request, time
B = "https://data-api.binance.vision/api/v3"
get = lambda p: json.load(urllib.request.urlopen(B + p, timeout=60))
STABLE = {"USDC","FDUSD","TUSD","USDP","DAI","BUSD","EUR","AEUR","EURI","USDE","XUSD","BFUSD","RLUSD","USD1","PAXG","WBTC","WBETH","BNSOL"}
info = get("/exchangeInfo?permissions=SPOT")["symbols"]
usdt = {s["symbol"]: s for s in info if s["quoteAsset"] == "USDT" and s["status"] == "TRADING" and s.get("isSpotTradingAllowed")}
tick = {t["symbol"]: t for t in get("/ticker/24hr") if t["symbol"] in usdt}
book = {t["symbol"]: t for t in get("/ticker/bookTicker") if t["symbol"] in usdt}
rows = []
for sym, s in usdt.items():
    t = tick.get(sym); b = book.get(sym)
    if not t or not b: continue
    bid, ask = float(b["bidPrice"]), float(b["askPrice"])
    if bid <= 0 or ask <= 0: continue
    rows.append(dict(symbol=sym, base=s["baseAsset"], stable_or_wrapped=s["baseAsset"] in STABLE,
                     quote_vol_24h=float(t["quoteVolume"]), chg_24h=float(t["priceChangePercent"]),
                     spread_bps=(ask - bid) / ((ask + bid) / 2) * 1e4, last=float(t["lastPrice"])))
rows.sort(key=lambda r: -r["quote_vol_24h"])
json.dump(dict(ts=int(time.time()), rows=rows), open("data/universe.json", "w"), indent=0)
print("TRADING USDT spot pairs:", len(rows))
for th in (1e9, 1e8, 5e7, 2e7, 1e7, 1e6):
    print(f"  24h volume >= ${th:,.0f}: {sum(r['quote_vol_24h']>=th and not r['stable_or_wrapped'] for r in rows)}")
print("top 30 by 24h USDT volume (excl. stables/wrapped):")
for r in [r for r in rows if not r["stable_or_wrapped"]][:30]:
    print(f"  {r['symbol']:12s} vol ${r['quote_vol_24h']/1e6:9.1f}M  spread {r['spread_bps']:6.2f}bps  24h {r['chg_24h']:+6.1f}%")
