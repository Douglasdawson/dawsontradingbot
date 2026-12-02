"""Round 3 universe (docs/backtest-orb-ronda3.md): daily 2019 stats from Alpaca, then a fixed-seed random sample.

    python3 universe.py stats SYMBOLS.txt OUT.json     # where the keys are (needs ALPACA_API_KEY / ALPACA_SECRET_KEY); read-only
    python3 universe.py pick STATS.json OUT.txt        # the pre-registered filters, then 250 symbols at random (seed 20261202)
Selection looks only at 2019, a year before the test period, so the sample does not know which stocks did well later.
"""
import json
import os
import random
import statistics
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

U60 = ("TSLA NVDA META GOOGL ORCL JPM XOM COST AMD NFLX AAPL MSFT AMZN AVGO CRM ADBE INTC QCOM TXN MU AMAT LRCX PYPL V MA BAC "
       "WFC C GS MS BA CAT DE GE HD LOW NKE MCD SBUX DIS KO PEP WMT TGT PG JNJ PFE MRK UNH LLY ABBV CVX COP SLB OXY CMCSA T VZ GM F").split()
MIN_PRICE, MIN_VOLUME, MIN_RANGE, MIN_DAYS, SAMPLE, SEED = 10.0, 1_000_000, 0.5, 240, 250, 20261202


def _get(q, headers):
    for attempt in range(8):
        try:
            req = urllib.request.Request("https://data.alpaca.markets/v2/stocks/bars?" + urllib.parse.urlencode(q), headers=headers)
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except Exception:
            if attempt == 7:
                raise
            time.sleep(min(60, 5 * 2 ** attempt))


def chunk_stats(syms, headers):
    out, token = {}, None
    while True:
        q = {"symbols": ",".join(syms), "timeframe": "1Day", "start": "2019-01-01T00:00:00Z", "end": "2020-01-01T00:00:00Z",
             "feed": "sip", "limit": 10000, "adjustment": "raw"}
        if token:
            q["page_token"] = token
        d = _get(q, headers)
        for s, bars in (d.get("bars") or {}).items():
            out.setdefault(s, []).extend(bars)
        token = d.get("next_page_token")
        if not token:
            return out


def stats(argv):
    syms = [l.split("|")[0].strip() for l in open(argv[0]) if l.strip()]
    headers = {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"], "APCA-API-SECRET-KEY": os.environ["ALPACA_SECRET_KEY"]}
    chunks = [syms[i:i + 100] for i in range(0, len(syms), 100)]
    res = {}
    with ThreadPoolExecutor(4) as ex:
        for part in ex.map(lambda c: chunk_stats(c, headers), chunks):
            for s, bars in part.items():
                res[s] = {"days": len(bars), "close": statistics.median(b["c"] for b in bars),
                          "volume": statistics.median(b["v"] for b in bars),
                          "range": statistics.median(b["h"] - b["l"] for b in bars)}
    json.dump(res, open(argv[1], "w"))
    print("symbols with 2019 data:", len(res), "of", len(syms))


def pick(argv):
    st = json.load(open(argv[0]))
    ok = sorted(s for s, v in st.items() if v["days"] >= MIN_DAYS and v["close"] >= MIN_PRICE and v["volume"] >= MIN_VOLUME
                and v["range"] >= MIN_RANGE and s not in U60)
    got = sorted(random.Random(SEED).sample(ok, min(SAMPLE, len(ok))))
    open(argv[1], "w").write("\n".join(got) + "\n")
    print("pass the filters:", len(ok), "sampled:", len(got))


if __name__ == "__main__":
    {"stats": stats, "pick": pick}[sys.argv[1]](sys.argv[2:])
