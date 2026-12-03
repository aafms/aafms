import json, urllib.request, time, statistics as st
B="https://data-api.binance.vision/api/v3"
def get(p): return json.load(urllib.request.urlopen(B+p, timeout=20))
def ema(x,n):
    k=2/(n+1); e=x[0]; out=[]
    for v in x: e=v*k+e*(1-k); out.append(e)
    return out
def atr(h,l,c,n=14):
    tr=[h[0]-l[0]]+[max(h[i]-l[i],abs(h[i]-c[i-1]),abs(l[i]-c[i-1])) for i in range(1,len(c))]
    a=sum(tr[:n])/n
    for t in tr[n:]: a=(a*(n-1)+t)/n
    return a
now=get("/time")["serverTime"]
print("clock skew ms:", int(time.time()*1000)-now)
for s in ["BTCUSDT","ETHUSDT"]:
    print("=====",s)
    for iv,lim in [("1d",400),("4h",400),("1h",300)]:
        k=get(f"/klines?symbol={s}&interval={iv}&limit={lim}")
        k=[x for x in k if x[6]<now]  # closed only
        o,h,l,c,v=[[float(x[i]) for x in k] for i in (1,2,3,4,5)]
        e20,e50,e200=ema(c,20)[-1],ema(c,50)[-1],ema(c,200)[-1]
        a=atr(h,l,c); rv=v[-1]/st.mean(v[-21:-1])
        hi20,lo20=max(h[-20:]),min(l[-20:])
        ch=lambda n:(c[-1]/c[-1-n]-1)*100
        print(f"{iv}: close={c[-1]:.2f} ema20={e20:.2f} ema50={e50:.2f} ema200={e200:.2f} ATR14={a:.2f} ({a/c[-1]*100:.2f}%) relVol={rv:.2f} hi20={hi20:.2f} lo20={lo20:.2f} chg5={ch(5):.1f}% chg20={ch(20):.1f}% lastClose={time.strftime('%Y-%m-%d %H:%M',time.gmtime(k[-1][6]/1000+3*3600))}RYD")
        if iv=="1d": print("  1d last 7 closes:",[round(x) for x in c[-7:]], " lows:",[round(x) for x in l[-7:]])
    d=get(f"/depth?symbol={s}&limit=100")
    bid=float(d["bids"][0][0]); ask=float(d["asks"][0][0]); mid=(bid+ask)/2
    for usd in (300,1000):
        rem=usd; cost=0; q=0
        for p,qq in d["asks"]:
            p=float(p);qq=float(qq); take=min(qq,rem/p); q+=take; cost+=take*p; rem-=take*p
            if rem<=1e-9: break
        print(f"  buy {usd} USDT: avg={cost/q:.2f} slippage vs mid={(cost/q/mid-1)*1e4:.2f} bps; spread={(ask-bid)/mid*1e4:.3f} bps")
