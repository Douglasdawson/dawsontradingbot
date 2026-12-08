"""Do Alpaca daily bars exist for every ticker that left the S&P 500 since 2016? Read-only.

    python3 -I backtest/pit_coverage.py      # with ALPACA_API_KEY and ALPACA_SECRET_KEY in the environment; needs pit500.json from pit_sp500.py in the current directory
"""
# Do Alpaca's daily bars exist for the tickers that left the S&P 500 since 2016? (read-only, daily bars, raw prices)
import json, os, time, urllib.parse, urllib.request, collections, datetime
H = {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"], "APCA-API-SECRET-KEY": os.environ["ALPACA_SECRET_KEY"]}
P = json.load(open("pit500.json"))
gone = P["gone"]
last_change = {}
for d, a, r in P["changes"]:
    if r: last_change.setdefault(r, d)          # changes are newest first: the first hit is the latest removal date
def get(q):
    for attempt in range(6):
        try:
            req = urllib.request.Request("https://data.alpaca.markets/v2/stocks/bars?" + urllib.parse.urlencode(q), headers=H)
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except Exception as e:
            if attempt == 5: raise
            time.sleep(5 * 2 ** attempt)
res = {}
for i in range(0, len(gone), 50):
    chunk, token = gone[i:i + 50], None
    while True:
        q = {"symbols": ",".join(chunk), "timeframe": "1Day", "start": "2016-01-01T00:00:00Z", "end": "2026-12-01T00:00:00Z",
             "feed": "sip", "limit": 10000, "adjustment": "raw"}
        if token: q["page_token"] = token
        d = get(q)
        for s, bars in (d.get("bars") or {}).items():
            res.setdefault(s, []).extend((b["t"][:10], b["c"], b["v"]) for b in bars)
        token = d.get("next_page_token")
        if not token: break
    time.sleep(0.5)
out = {}
for s in gone:
    b = res.get(s)
    out[s] = None if not b else {"first": b[0][0], "last": b[-1][0], "n": len(b), "tail": b[-5:]}
json.dump(out, open("coverage.json", "w"))
have = [s for s in gone if out[s]]
print("gone tickers:", len(gone), "with Alpaca daily data:", len(have), "without:", len(gone) - len(have))
print("without data (first 40):", [s for s in gone if not out[s]][:40])
# does the data reach the day the ticker left the index?
ok = late = 0
gaps = []
for s in have:
    rem = last_change.get(s)
    if not rem: continue
    lag = (datetime.date.fromisoformat(rem) - datetime.date.fromisoformat(out[s]["last"])).days
    if lag <= 7: ok += 1          # data runs to within a week of the removal (or beyond)
    else: gaps.append((s, rem, out[s]["last"], lag))
print("data reaches the removal date (within 7 days):", ok, "of", ok + len(gaps), "with data and a removal date")
print("data ends earlier than the removal (first 12):", sorted(gaps, key=lambda g: -g[3])[:12])
for s in ("SIVB", "FRC", "ATVI", "TWTR", "CELG", "RTN", "XLNX", "ABMD"):
    print(s, out.get(s) and {k: out[s][k] for k in ("first", "last", "n")}, "removal", last_change.get(s))
