"""Alpaca market data, SHADOW ONLY: it is compared with Yahoo, it never decides anything (stdlib only).

Yahoo stays the source of every decision. This module downloads the same 5-minute bars from Alpaca's data
API (free plan: IEX = one exchange in real time; SIP = all exchanges, at least 15 min old), converts them to
Yahoo's JSON shape so trader-entry's own rule can run on them, and after the close writes
$TRADER_HOME/shadow/<date>.json with how far the sources differ and whether the same trigger would have fired.
Any failure here is logged and ignored. Read-only: only GET on data.alpaca.markets, no order endpoint.
"""
import calendar
import datetime
import json
import os
import time
import urllib.parse

import broker as B

DATA = "https://data.alpaca.markets"        # fixed, like broker.BASE
STEP = 300
LAG_MAX = 900                               # a bar first seen later than this (restart, outage) is not a latency sample
EOD_AFTER_MIN = 20                          # SIP data must be 15+ min old
EOD_TRIES = 3
SEEN = {}                                   # (date, sym, bar start, source) -> seconds after the bar closed it first showed
_tries = {}


def client(env=None):
    """A read-only data client, or None without keys or with DATA_SHADOW=off."""
    env = os.environ if env is None else env
    if env.get("DATA_SHADOW") == "off" or not env.get("ALPACA_API_KEY") or not env.get("ALPACA_SECRET_KEY"):
        return None
    return B.Alpaca(env["ALPACA_API_KEY"], env["ALPACA_SECRET_KEY"], base=DATA)


def _rfc(epoch):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def _epoch(rfc):
    return calendar.timegm(time.strptime(rfc[:19], "%Y-%m-%dT%H:%M:%S"))


def bars(cl, sym, start, end=None, feed="iex"):
    """All 5-minute bars of one symbol between two epochs -> [{"t","o","h","l","c","v"}] (t = bar start, epoch)."""
    out, token = [], None
    while True:
        q = {"timeframe": "5Min", "start": _rfc(start), "feed": feed, "limit": 10000, "adjustment": "raw", "sort": "asc"}
        if end:
            q["end"] = _rfc(end)
        if token:
            q["page_token"] = token
        data = cl._ok("GET", "/v2/stocks/%s/bars" % urllib.parse.quote(sym), query=q) or {}
        out += [{"t": _epoch(b["t"]), "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b.get("v", 0)}
                for b in data.get("bars") or []]
        token = data.get("next_page_token")
        if not token:
            return out


def to_yahoo(sym, rows):
    """Alpaca bars -> the text Yahoo's v8 chart would send, so E.parse_chart/E.evaluate work on it unchanged.
    regularMarketTime = the end of the last bar received (the best 'how fresh is this' a bar feed can give)."""
    meta = {"symbol": sym.upper().replace(".", "-"), "dataGranularity": "5m"}
    if rows:
        meta["regularMarketTime"] = rows[-1]["t"] + STEP
    q = {k: [r[k[0]] for r in rows] for k in ("open", "high", "low", "close", "volume")}
    return json.dumps({"chart": {"result": [{"meta": meta, "timestamp": [r["t"] for r in rows],
                                             "indicators": {"quote": [q]}}], "error": None}})


def _grid(rows, lo, hi):
    return [r for r in rows if lo <= r["t"] < hi and r["t"] % STEP == 0]


def diff(ref, alt):
    """How far two bar lists differ, in cents, on the bars they share."""
    a = {b["t"]: b for b in alt}
    pairs = [(b, a[b["t"]]) for b in ref if b["t"] in a]
    c = lambda x, y: abs(round((x - y) * 100))           # noqa: E731
    cl = [c(x["c"], y["c"]) for x, y in pairs]
    hl = [max(c(x["h"], y["h"]), c(x["l"], y["l"])) for x, y in pairs]
    return {"bars": len(alt), "common": len(pairs), "missing": len(ref) - len(pairs),
            "close_mean": round(sum(cl) / len(cl), 2) if cl else None, "close_max": max(cl, default=None),
            "hl_max": max(hl, default=None), "same_close": sum(1 for x in cl if x <= 1)}


def full_days(rows, E):
    """Days with all 78 regular 5-minute bars: what the Time Machine can use as a past session."""
    days = {}
    for r in rows:
        if r["t"] % STEP:
            continue
        et = E.to_eastern(E.utc_of(r["t"]))
        if 9 * 60 + 30 <= et.hour * 60 + et.minute < 16 * 60:
            days.setdefault(et.date(), set()).add(et.hour * 60 + et.minute)
    return sum(1 for s in days.values() if len(s) == 78)


def trigger_of(E, sym, rows, now_utc, cfg):
    """What trader-entry's own rule says about these bars: the same rule that decides for real."""
    res = E.evaluate(E.parse_chart(to_yahoo(sym, rows), sym), now_utc, cfg=cfg)
    t = res.get("trigger") or {}
    return {"status": res["status"], "at": t.get("close_time"), "price": t.get("price"),
            "or_high": (res.get("opening_range") or {}).get("high")}


# ---------------------------------------------------------------- live latency (no Alpaca call in the decision path)

def note(day, sym, source, rows, now_ts):
    """First time a source returned a bar that had already closed: seconds after its close. Memory only."""
    for r in rows:
        lag = now_ts - (r["t"] + STEP)
        key = (day, sym, r["t"], source)
        if 0 <= lag <= LAG_MAX and key not in SEEN:
            SEEN[key] = lag


def wrap_yahoo(E, day_of=lambda: None):
    """Replace E.yahoo_get by a pass-through that also notes when Yahoo showed each closed bar. Never alters the text."""
    real = E.yahoo_get

    def yahoo_get(path):
        text = real(path)
        try:
            if "range=1d&interval=5m" in path:
                sym = path.split("/chart/")[1].split("?")[0]
                note(day_of(), sym, "yahoo", E.parse_chart(text, sym)["bars"], time.time())
        except Exception:
            pass
        return text
    E.yahoo_get = yahoo_get
    return real


def live(cl, E, symbols, day, open_ts, log=print):
    """One pass while the market is open: asks Alpaca IEX for today's bars to time their arrival. Stops at the first failure."""
    for sym in symbols:
        try:
            note(day, sym, "iex", bars(cl, sym, open_ts), time.time())
        except Exception as e:
            log("shadow live: %s: %s (skipped this pass)" % (type(e).__name__, str(e)[:100]))
            return


# ---------------------------------------------------------------- after the close

def path_of(root, day):
    return os.path.join(root, "shadow", "%s.json" % day)


def lag_summary(day):
    out = {}
    for (d, _, _, src), lag in SEEN.items():
        if d == day:
            out.setdefault(src, []).append(lag)
    return {s: {"n": len(v), "mean": round(sum(v) / len(v)), "max": max(v)} for s, v in out.items()}


def eod_due(root, now_et, sess, E):
    day = now_et.date()
    if not sess or os.path.exists(path_of(root, day.isoformat())) or _tries.get(day, 0) >= EOD_TRIES:
        return False
    return now_et >= datetime.datetime.combine(day, sess[1]) + datetime.timedelta(minutes=EOD_AFTER_MIN)


def eod(cl, E, symbols, day, cfg, root, log=print):
    """Downloads the day from Alpaca (IEX and SIP) and from Yahoo, compares, and writes shadow/<day>.json."""
    _tries[day] = _tries.get(day, 0) + 1
    sess = E.session(day)
    opn = datetime.datetime.combine(day, sess[0])
    close = datetime.datetime.combine(day, sess[1])
    lo, hi = (calendar.timegm(E.eastern_to_utc(x).timetuple()) for x in (opn, close))
    now_utc = E.eastern_to_utc(close + datetime.timedelta(minutes=EOD_AFTER_MIN))
    today = E.to_eastern(E.utc_now()).date()
    doc = {"date": day.isoformat(), "made_at": E.iso(E.utc_now()), "lag": lag_summary(day.isoformat()), "symbols": {}}
    for sym in symbols:
        try:
            y = _grid(E.get_chart(sym, "5m", day, None, today)["bars"], lo, hi)
            v = {"yahoo": {"bars": len(y), "trigger": trigger_of(E, sym, y, now_utc, cfg)}}
            for feed in ("iex", "sip"):
                a = _grid(bars(cl, sym, lo, hi, feed), lo, hi)
                v[feed] = dict(diff(y, a), trigger=trigger_of(E, sym, a, now_utc, cfg))
                v[feed]["or_high_diff"] = (None if None in (v[feed]["trigger"]["or_high"], v["yahoo"]["trigger"]["or_high"])
                                           else round(abs(v[feed]["trigger"]["or_high"] - v["yahoo"]["trigger"]["or_high"]) * 100))
                v[feed]["same_entry"] = v[feed]["trigger"]["status"] == v["yahoo"]["trigger"]["status"] and \
                    v[feed]["trigger"]["at"] == v["yahoo"]["trigger"]["at"]
            v["full_days"] = {"yahoo": full_days(E.parse_chart(E.yahoo_get(E.chart_path(sym, "60d", "5m")), sym)["bars"], E),
                              "sip": full_days(bars(cl, sym, hi - 100 * 86400, hi, "sip"), E)}
            doc["symbols"][sym] = v
        except Exception as e:
            log("shadow eod %s: %s: %s" % (sym, type(e).__name__, str(e)[:100]))
            doc["symbols"][sym] = {"error": "%s: %s" % (type(e).__name__, str(e)[:100])}
    if any("error" not in v for v in doc["symbols"].values()):
        os.makedirs(os.path.dirname(path_of(root, day)), exist_ok=True)
        tmp = path_of(root, day) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
        os.replace(tmp, path_of(root, day))
        for k in [k for k in SEEN if k[0] == day.isoformat()]:
            del SEEN[k]
    return doc
