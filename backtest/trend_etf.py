"""Monthly trend rule on 5 ETF (docs/prereg-tendencia-etf.md; exam in docs/examen-estrategias.md). Stdlib only.

    python3 backtest/trend_etf.py fetch DIR      # daily bars, adjustment=all, from Alpaca (keys in the environment)
    python3 backtest/trend_etf.py design DIR     # simulator check on the design window only (up to 2022-12-31)
    python3 backtest/trend_etf.py reserved DIR   # opens the reserved window (2023 onwards): ONE look per idea, see the exam

Model (as pre-registered): each ETF has its own sleeve worth 1/5 of the capital, never rebalanced between sleeves. At each
month-end close a sleeve is in the ETF if the close is above its mean of the last 10 month-end closes (variant A) or above
its 200-session mean (variant B), else in cash at 0 %. The order fills at the NEXT session's open. Buy and hold = the same
sleeves always in, bought at the same first open. Cost per share and side: 1 cent + 0.0035 USD commission (central), 5 cent
+ 0.0035 (high), charged as a fraction of the open price on every buy and every sell. Fractional shares are allowed.
"Best ETF" for criterion 4 = the sleeve with the largest gain of the rule inside the window.
"""
import bisect
import gzip
import json
import os
import random
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch as F  # noqa: E402
import run as B  # noqa: E402

ETFS = ["SPY", "EFA", "TLT", "GLD", "DBC"]
START, END = "2000-01-01", "2026-12-08"       # END is exclusive: the last closed session is 2026-12-07
DESIGN_END, RESERVED_START = "2022-12-31", "2023-01-01"
COMM = 0.0035
COST = {"central": 0.01 + COMM, "alto": 0.05 + COMM}
REPS = 10000


def fetch(outdir):
    headers = {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"], "APCA-API-SECRET-KEY": os.environ["ALPACA_SECRET_KEY"]}
    os.makedirs(outdir, exist_ok=True)
    for sym in ETFS:
        bars, token = [], None
        while True:
            q = {"timeframe": "1Day", "start": START + "T00:00:00Z", "end": END + "T00:00:00Z", "feed": "sip",
                 "limit": 10000, "adjustment": "all", "sort": "asc"}
            if token:
                q["page_token"] = token
            d = F._get("/v2/stocks/%s/bars" % sym, q, headers)
            bars += d.get("bars") or []
            token = d.get("next_page_token")
            if not token:
                break
        doc = {"d": [b["t"][:10] for b in bars], "o": [b["o"] for b in bars], "c": [b["c"] for b in bars]}
        with gzip.open(os.path.join(outdir, sym + ".json.gz"), "wt") as fh:
            json.dump(doc, fh)
        print(sym, len(bars), doc["d"][0], doc["d"][-1], flush=True)


def load(datadir):
    docs = {s: json.load(gzip.open(os.path.join(datadir, s + ".json.gz"), "rt")) for s in ETFS}
    common = sorted(set.intersection(*[set(d["d"]) for d in docs.values()]))
    out = {"dates": common}
    for s, d in docs.items():
        ix = {x: i for i, x in enumerate(d["d"])}
        out[s] = {"o": [d["o"][ix[x]] for x in common], "c": [d["c"][ix[x]] for x in common]}
    return out


def signal(c, mends, variant, k):
    """True/False at month-end number k; None while the mean is undefined."""
    m = mends[k]
    if variant == "A":
        return c[m] > sum(c[j] for j in mends[k - 9:k + 1]) / 10 if k >= 9 else None
    return c[m] > sum(c[m - 199:m + 1]) / 200 if m >= 199 else None


def sleeve(o, c, execs, flags, init, v0, t0, t1, cost):
    """Value of one sleeve at each close t0..t1. execs = open-fill days, flags = the state set on each of them."""
    ex = dict(zip(execs, flags))
    v, state, out = v0, init, []
    for t in range(t0, t1 + 1):
        new = ex.get(t, state)
        if state and new:
            v *= c[t] / c[t - 1]
        elif state:
            v *= o[t] / c[t - 1] * (1 - cost / o[t])
        elif new:
            v *= c[t] / o[t] * (1 - cost / o[t])
        state = new
        out.append(v)
    return out


def metrics(series, dates, t0):
    """series[i] = equity at close t0+i, base 1.0 at close t0-1 -> (CAGR, max drawdown, days from the worst peak to recovery)."""
    d0, d1 = date.fromisoformat(dates[t0 - 1]), date.fromisoformat(dates[t0 + len(series) - 1])
    cagr = series[-1] ** (365.25 / (d1 - d0).days) - 1
    peak, pk, worst, w_pk, w_tr = 1.0, -1, 0.0, -1, -1
    for i, x in enumerate(series):
        if x > peak:
            peak, pk = x, i
        if 1 - x / peak > worst:
            worst, w_pk, w_tr = 1 - x / peak, pk, i
    top = 1.0 if w_pk < 0 else series[w_pk]
    rec = next((i for i in range(w_tr + 1, len(series)) if series[i] >= top), None)
    p_day = d0 if w_pk < 0 else date.fromisoformat(dates[t0 + w_pk])
    return cagr, worst, None if rec is None else (date.fromisoformat(dates[t0 + rec]) - p_day).days


def maxdd(series):
    peak, worst = 1.0, 0.0
    for x in series:
        peak = max(peak, x)
        worst = max(worst, 1 - x / peak)
    return worst


class Model:
    def __init__(self, data):
        self.data, self.dates = data, data["dates"]
        n = len(self.dates)
        self.mends = [i for i in range(n - 1) if self.dates[i][:7] != self.dates[i + 1][:7]]     # last session of each month
        c = data["SPY"]["c"]
        self.k0 = max(next(k for k in range(len(self.mends)) if signal(c, self.mends, v, k) is not None) for v in "AB")
        self.execs = [m + 1 for m in self.mends]
        self.first = self.execs[self.k0]
        self.ks = range(self.k0, len(self.execs))
        self.sig = {v: {s: {k: bool(signal(data[s]["c"], self.mends, v, k)) for k in self.ks} for s in ETFS} for v in "AB"}

    def window(self, lo, hi):
        t0 = max(self.first, bisect.bisect_left(self.dates, lo))
        return t0, bisect.bisect_right(self.dates, hi) - 1

    def values(self, variant, base, t1, cost, only=None):
        """{etf: sleeve values at closes base..t1}; variant None = buy and hold."""
        res = {}
        for s in only or ETFS:
            fl = [True if variant is None else self.sig[variant][s][k] for k in self.ks]
            full = sleeve(self.data[s]["o"], self.data[s]["c"], [self.execs[k] for k in self.ks], fl, False, 1.0, self.first - 1, t1, cost)
            res[s] = full[base - (self.first - 1):]
        return res

    def trades(self, variant, t0, t1):
        n = 0
        for s in ETFS:
            prev = next((self.sig[variant][s][k] for k in reversed(self.ks) if self.execs[k] < t0), False)
            for k in self.ks:
                if t0 <= self.execs[k] <= t1:
                    n += self.sig[variant][s][k] != prev
                    prev = self.sig[variant][s][k]
        return n


def rebased(vals, names):
    p = [sum(x) / len(names) for x in zip(*[vals[s] for s in names])]
    return [x / p[0] for x in p[1:]]


def report(datadir, which):
    M = Model(load(datadir))
    dates = M.dates
    for s in ETFS:          # simulator self-check: buy and hold of a sleeve = price ratio less the entry cost
        c, o = M.data[s]["c"], M.data[s]["o"]
        v = sleeve(o, c, [M.first], [True], False, 1.0, M.first, len(dates) - 1, COST["central"])[-1]
        assert abs(v - c[-1] / o[M.first] * (1 - COST["central"] / o[M.first])) < 1e-9, s
    lo, hi = ("0000", DESIGN_END) if which == "design" else (RESERVED_START, "9999")
    t0, t1 = M.window(lo, hi)
    print("data %s..%s | first fill %s | window %s..%s (%d sessions)" % (dates[0], dates[-1], dates[M.first], dates[t0], dates[t1], t1 - t0 + 1))
    for cname, cost in COST.items():
        bh = M.values(None, t0 - 1, t1, cost)
        sb = rebased(bh, ETFS)
        bcg, bdd, brc = metrics(sb, dates, t0)
        print("[%s] buy&hold: CAGR %.2f%% maxDD %.2f%% recovery %s d" % (cname, 100 * bcg, 100 * bdd, brc))
        for v in "AB":
            r = M.values(v, t0 - 1, t1, cost)
            sr = rebased(r, ETFS)
            cg, dd, rc = metrics(sr, dates, t0)
            print("[%s | %s] rule: CAGR %.2f%% maxDD %.2f%% recovery %s d | DD ratio %.2f (needs <= 0.70), CAGR gap %+.2f pts (needs >= -3) | %.1f trades/yr"
                  % (cname, v, 100 * cg, 100 * dd, rc, dd / bdd, 100 * (cg - bcg), M.trades(v, t0, t1) / ((t1 - t0 + 1) / 252.0)))
            if which != "reserved" or cname != "central":
                continue
            gain = {s: r[s][-1] - r[s][0] for s in ETFS}
            best = max(gain, key=gain.get)
            rest = [s for s in ETFS if s != best]
            lcg, ldd, _ = metrics(rebased(r, rest), dates, t0)
            lbcg, lbdd, _ = metrics(rebased(bh, rest), dates, t0)
            print("   without the best sleeve (%s): DD ratio %.2f, CAGR gap %+.2f pts | sleeve gains %s"
                  % (best, ldd / lbdd, 100 * (lcg - lbcg), {k: round(x, 3) for k, x in gain.items()}))
            rnd = random.Random("%d-trend-%s" % (B.SEED, v))
            dec = [k for k in M.ks if t0 <= M.execs[k] <= t1]
            prior = {s: next((M.sig[v][s][k] for k in reversed(M.ks) if M.execs[k] < t0), False) for s in ETFS}
            base = sum(r[s][0] for s in ETFS) / len(ETFS)
            worse = 0
            for _ in range(REPS):
                vals = []
                for s in ETFS:
                    fl = [M.sig[v][s][k] for k in dec]
                    rnd.shuffle(fl)
                    vals.append(sleeve(M.data[s]["o"], M.data[s]["c"], [M.execs[k] for k in dec], fl, prior[s], r[s][0], t0, t1, cost))
                worse += maxdd([sum(x) / len(ETFS) / base for x in zip(*vals)]) > dd
            print("   control: the rule's maxDD is lower than that of %.1f%% of %d shuffles (needs >= 95%%)" % (100.0 * worse / REPS, REPS))


if __name__ == "__main__":
    fetch(sys.argv[2]) if sys.argv[1] == "fetch" else report(sys.argv[2], sys.argv[1])
