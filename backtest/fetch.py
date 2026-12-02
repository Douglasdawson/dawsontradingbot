"""Downloads 10 years of 5-minute SIP bars from Alpaca's data API (read-only, stdlib only).

usage: python3 fetch.py OUTDIR SYMBOL[,SYMBOL...] [FIRST_YEAR [LAST_YEAR]]
Keys come from ALPACA_API_KEY / ALPACA_SECRET_KEY in the environment and are never printed or written.
One OUTDIR/<SYM>.json.gz per symbol: {"t": [...], "o": [...], "h": [...], "l": [...], "c": [...], "v": [...]}.
Only 13:30-21:00 UTC bars are kept (covers the regular session in summer and winter time). Existing files are skipped,
so a rerun resumes. Throttled to RATE calls a minute, well under the free plan's 200.
"""
import calendar
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DATA = "https://data.alpaca.markets"
RATE = 100
END = "2026-12-01T00:00:00Z"                # the pre-registered last day is 30-nov-2026 (SIP must also be 15+ min old)
_last = [0.0]


def _get(path, query, headers):
    for attempt in range(6):
        wait = 60.0 / RATE - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        req = urllib.request.Request("%s%s?%s" % (DATA, path, urllib.parse.urlencode(query)), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 5:
                time.sleep(5 * 2 ** attempt)
                continue
            raise RuntimeError("HTTP %s on %s" % (e.code, path))
        except (urllib.error.URLError, TimeoutError):
            if attempt == 5:
                raise
            time.sleep(5 * 2 ** attempt)


def _epoch(rfc):
    return calendar.timegm(time.strptime(rfc[:19], "%Y-%m-%dT%H:%M:%S"))


def year_bars(sym, year, headers):
    out, token = [], None
    while True:
        q = {"timeframe": "5Min", "start": "%d-01-01T00:00:00Z" % year, "end": min("%d-01-01T00:00:00Z" % (year + 1), END),
             "feed": "sip", "limit": 10000, "adjustment": "raw", "sort": "asc"}
        if token:
            q["page_token"] = token
        d = _get("/v2/stocks/%s/bars" % urllib.parse.quote(sym), q, headers)
        out += d.get("bars") or []
        token = d.get("next_page_token")
        if not token:
            return out


def main(argv):
    outdir, syms = argv[0], argv[1].split(",")
    first = int(argv[2]) if len(argv) > 2 else 2016
    last = int(argv[3]) if len(argv) > 3 else 2026
    headers = {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"], "APCA-API-SECRET-KEY": os.environ["ALPACA_SECRET_KEY"]}
    os.makedirs(outdir, exist_ok=True)
    for sym in syms:
        path = os.path.join(outdir, sym + ".json.gz")
        if os.path.exists(path):
            continue
        cols = {k: [] for k in "tohlcv"}
        for year in range(first, last + 1):
            for b in year_bars(sym, year, headers):
                t = _epoch(b["t"])
                if 13 * 3600 + 1800 <= t % 86400 < 21 * 3600:
                    for k, v in zip("tohlcv", (t, b["o"], b["h"], b["l"], b["c"], b.get("v", 0))):
                        cols[k].append(v)
        tmp = path + ".tmp"
        with gzip.open(tmp, "wt", encoding="utf-8") as fh:
            json.dump(cols, fh, separators=(",", ":"))
        os.replace(tmp, path)
        print("%s %d bars" % (sym, len(cols["t"])), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
