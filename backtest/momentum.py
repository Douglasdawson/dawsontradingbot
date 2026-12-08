"""Monthly 12-1 momentum on US stocks (docs/prereg-momentum-acciones.md; exam in docs/examen-estrategias.md). Stdlib only.

    python3 backtest/momentum.py fetch DIR PITDIR   # daily bars (adjustment=all) for every ticker in the pit*.json snapshots; keys in the environment
    python3 backtest/momentum.py design DIR PITDIR  # simulator check on the design window only (first orders Jan 2017 to Dec 2022)
    python3 backtest/momentum.py reserved DIR PITDIR  # opens the reserved window (3-jan-2023 on): ONE look per idea

PITDIR holds pit500.json (pit_sp500.py) and pit_400_600.json (pit_sp400_600.py). Model as pre-registered: universe = members on
1 January of the decision year, eligible with 253+ closes, close >= 5 USD, 20-day mean dollar volume >= 5 M; M = close(t-21) /
close(t-252) - 1; long the top 10 % (min 20), equal weight, rebalanced at the next open; benchmark = every eligible stock, equal
weight. Cost per side as a fraction of the traded value: buy pe, sell px, plus 0.0035 USD a share. A held stock whose bars end is
sold at its last close and the cash waits for the next rebalance.
"""
import bisect
import gzip
import json
import math
import os
import random
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch as F  # noqa: E402
import run as B  # noqa: E402

START, END = "2016-01-01", "2026-12-08"           # END exclusive: last closed session is 2026-12-07
DESIGN_END, RESERVED_START = "2022-12-31", "2023-01-03"
COMM = 0.0035
SCEN = {"central": (0.0007, 0.0002), "alto": (0.0014, 0.0004)}
REPS = 10000
ALPHA = 0.025                # one-sided level of conditions 1 and 5: 0.05 / N (N = hits on the reserved window, docs/examen-estrategias.md)


def signal_12_1(D, s, m):
    return D.cf[s][m - 21] / D.cf[s][m - 252] - 1.0


SIGNAL = signal_12_1         # backtest/high52.py swaps it for another ranking signal


def tickers(pitdir):
    a = json.load(open(os.path.join(pitdir, "pit500.json")))
    b = json.load(open(os.path.join(pitdir, "pit_400_600.json")))
    snaps = {y: set(a["snap"][y]) for y in a["snap"]}
    for idx in b:
        for y, lst in b[idx]["snap"].items():
            snaps[y] = snaps.get(y, set()) | set(lst)
    return {int(y): s for y, s in snaps.items() if "2016" <= y <= "2026"}


def fetch(outdir, pitdir):
    headers = {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"], "APCA-API-SECRET-KEY": os.environ["ALPACA_SECRET_KEY"]}
    os.makedirs(outdir, exist_ok=True)
    allt = sorted(set().union(*tickers(pitdir).values()))
    bad = []

    def chunk(syms, res):
        token = None
        part = {}
        try:
            while True:
                q = {"symbols": ",".join(syms), "timeframe": "1Day", "start": START + "T00:00:00Z", "end": END + "T00:00:00Z",
                     "feed": "sip", "limit": 10000, "adjustment": "all"}
                if token:
                    q["page_token"] = token
                d = F._get("/v2/stocks/bars", q, headers)
                for s, bars in (d.get("bars") or {}).items():
                    part.setdefault(s, []).extend(bars)
                token = d.get("next_page_token")
                if not token:
                    break
        except RuntimeError:
            if len(syms) == 1:
                bad.append(syms[0])
                return
            h = len(syms) // 2
            chunk(syms[:h], res)
            chunk(syms[h:], res)
            return
        res.update(part)

    for i in range(0, len(allt), 100):
        path = os.path.join(outdir, "chunk%03d.json.gz" % (i // 100))
        if os.path.exists(path):
            continue
        res = {}
        chunk(allt[i:i + 100], res)
        out = {s: {"d": [b["t"][:10] for b in bars], "o": [b["o"] for b in bars], "c": [b["c"] for b in bars],
                   "v": [b.get("v", 0) for b in bars]} for s, bars in res.items()}
        with gzip.open(path + ".tmp", "wt") as fh:
            json.dump(out, fh)
        os.replace(path + ".tmp", path)
        print(path, len(out), "symbols", flush=True)
    json.dump({"asked": len(allt), "rejected": bad}, open(os.path.join(outdir, "meta.json"), "w"))
    print("asked", len(allt), "rejected by the API", bad)


class Data:
    def __init__(self, datadir):
        files = [os.path.join(datadir, f) for f in sorted(os.listdir(datadir)) if f.startswith("chunk")]
        # calendar = every date any symbol of the first chunk traded (a day nobody trades is not a session)
        self.dates = sorted({d for v in json.load(gzip.open(files[0], "rt")).values() for d in v["d"]})
        ix = {d: i for i, d in enumerate(self.dates)}
        n = len(self.dates)
        self.o, self.c, self.cf, self.v, self.first, self.last = {}, {}, {}, {}, {}, {}
        for f in files:
            self._load(json.load(gzip.open(f, "rt")), ix, n)

    def _load(self, raw, ix, n):
        for s, v in raw.items():
            o, c, vol = [None] * n, [None] * n, [0.0] * n
            for d, a, b, x in zip(v["d"], v["o"], v["c"], v["v"]):
                i = ix.get(d)
                if i is None:
                    continue
                o[i], c[i], vol[i] = a, b, x or 0.0
            idx = [i for i in range(n) if c[i] is not None]
            if not idx:
                continue
            f, l = idx[0], idx[-1]
            cf, last = [None] * n, None
            for i in range(f, l + 1):
                last = c[i] if c[i] is not None else last
                cf[i] = last
            self.o[s], self.c[s], self.cf[s], self.v[s], self.first[s], self.last[s] = o, c, cf, vol, f, l

    def open(self, s, t):
        return self.o[s][t] if self.o[s][t] is not None else self.cf[s][t]


def decisions(D, members):
    """For each month-end m with enough history: (m, exec day, {eligible stock: M})."""
    out = []
    mends = [i for i in range(len(D.dates) - 1) if D.dates[i][:7] != D.dates[i + 1][:7] and i >= 252]
    for m in mends:
        y = int(D.dates[m][:4])
        if y not in members:
            continue
        elig = {}
        for s in members[y]:
            if s not in D.c or D.first[s] > m - 252 or D.last[s] < m + 1 or D.cf[s][m] is None or D.cf[s][m - 21] is None or D.cf[s][m - 252] is None:
                continue
            if D.cf[s][m] < 5.0:
                continue
            dv = sum((D.cf[s][j] or 0.0) * D.v[s][j] for j in range(m - 19, m + 1)) / 20.0
            if dv < 5e6:
                continue
            v = SIGNAL(D, s, m)
            if v is not None:                   # a signal may need more history than the 252-session filter (backtest/resmom.py)
                elig[s] = v
        if elig:
            out.append((m, m + 1, elig))
    return out


def pick(elig):
    n = max(20, math.ceil(0.1 * len(elig)))
    if len(elig) < 20:
        return []
    return [s for s, _ in sorted(elig.items(), key=lambda kv: (-kv[1], kv[0]))[:n]]


def simulate(D, decs, chosen, pe, px, t1):
    """Daily equity from the first exec day to t1 for a list of target baskets (one per decision). Returns (equity by day, per-period records)."""
    eq = {}
    shares, cash = {}, 1.0
    recs = []
    for k, (m, e, _) in enumerate(decs):
        basket = chosen[k]
        # value at the open of e of what we hold
        held = {s: q * D.open(s, e) if D.last[s] >= e else q * D.cf[s][D.last[s]] for s, q in shares.items()}
        V = cash + sum(held.values())
        pre = V
        n = len(basket)
        cost = 0.0
        newv = {}
        if n:
            T = V / n
            for _ in range(2):                       # second pass uses the first pass's cost estimate
                cost = 0.0
                for s in set(held) | set(basket):
                    o = D.open(s, e) if s in D.o and D.last[s] >= e else None
                    cur = held.get(s, 0.0)
                    tgt = T if s in basket else 0.0
                    if o is None:
                        continue
                    if tgt > cur:
                        cost += (tgt - cur) * (pe + COMM / o)
                    elif tgt < cur:
                        cost += (cur - tgt) * (px + COMM / o)
                T = (V - cost) / n
            newv = {s: T for s in basket}
        else:
            for s, h in held.items():
                o = D.open(s, e) if D.last[s] >= e else None
                cost += h * (px + (COMM / o if o else 0.0)) if o else 0.0
        trades = sum(1 for s in set(held) | set(basket) if abs(held.get(s, 0.0) - newv.get(s, 0.0)) > 1e-12)
        shares = {s: v / D.open(s, e) for s, v in newv.items()}
        cash = V - sum(newv.values()) - cost
        nxt = decs[k + 1][1] if k + 1 < len(decs) else t1 + 1
        for t in range(e, min(nxt, t1 + 1)):
            val = cash
            for s, q in shares.items():
                val += q * (D.cf[s][t] if D.cf[s][t] is not None else D.cf[s][D.last[s]])
            eq[t] = val
        recs.append({"e": e, "pre": pre, "cost": cost, "after": V - cost, "trades": trades, "n": n})
    return eq, recs


def metrics(series, d0, d1):
    cagr = series[-1] ** (365.25 / (d1 - d0).days) - 1
    peak, worst = 1.0, 0.0
    for x in series:
        peak = max(peak, x)
        worst = max(worst, 1 - x / peak)
    return cagr, worst


def report(datadir, pitdir, which):
    D = Data(datadir)
    members = tickers(pitdir)
    decs = decisions(D, members)
    t1 = len(D.dates) - 1
    lo = "0000" if which == "design" else RESERVED_START
    hi = DESIGN_END if which == "design" else "9999"
    ks = [k for k, (m, e, _) in enumerate(decs) if lo <= D.dates[e] <= hi]
    ke = ks[-1] if which == "design" else len(decs) - 1
    t_end = min(t1, (decs[ke + 1][1] - 1) if which == "design" and ke + 1 < len(decs) else t1)
    # the simulation always starts at the first decision (not just the window) so the state carried into the window is real
    pick_m = [pick(el) for _, _, el in decs]
    pick_u = [list(el) for _, _, el in decs]
    print("data %s..%s | symbols with bars %d of %d asked | decisions %d (first order %s) | window %s..%s"
          % (D.dates[0], D.dates[-1], len(D.c), len(set().union(*members.values())), len(decs), D.dates[decs[0][1]], D.dates[decs[ks[0]][1]], D.dates[t_end]))
    print("eligible per month: mean %.0f, min %d, max %d" % (sum(len(el) for _, _, el in decs) / len(decs), min(len(el) for _, _, el in decs), max(len(el) for _, _, el in decs)))
    res = {}
    for name, (pe, px) in SCEN.items():
        eqm, rm = simulate(D, decs[:ke + 1], pick_m[:ke + 1], pe, px, t_end)
        equ, ru = simulate(D, decs[:ke + 1], pick_u[:ke + 1], pe, px, t_end)
        res[name] = (eqm, rm, equ, ru)
    e0 = decs[ks[0]][1]
    d0 = date.fromisoformat(D.dates[e0 - 1])
    for name in SCEN:
        eqm, rm, equ, ru = res[name]
        # complete monthly periods inside the window: from exec k to exec k+1
        per = [k for k in ks if k + 1 <= ke]
        rM = [rm[k + 1]["after"] / rm[k]["after"] - 1 for k in per]
        rU = [ru[k + 1]["after"] / ru[k]["after"] - 1 for k in per]
        exc = [a - b for a, b in zip(rM, rU)]
        # equity of the window rebased: the day before the first exec the book holds the previous basket
        sm = [eqm[t] for t in range(e0, t_end + 1)]
        su = [equ[t] for t in range(e0, t_end + 1)]
        b0m, b0u = eqm.get(e0 - 1, 1.0), equ.get(e0 - 1, 1.0)       # close before the first fill of the window
        cg_m, dd_m = metrics([x / b0m for x in sm], d0, date.fromisoformat(D.dates[t_end]))
        cg_u, dd_u = metrics([x / b0u for x in su], d0, date.fromisoformat(D.dates[t_end]))
        if name == "central":
            dd_central = dd_m
        yrs = {}
        for k, x in zip(per, exc):
            yrs.setdefault(D.dates[decs[k][1]][:4], []).append(x)
        ops = sum(rm[k]["trades"] for k in ks)
        mean = lambda v: sum(v) / len(v)
        print("[%s] months %d | rule mean %.2f%%/month, universe %.2f%%/month, excess %+.3f pts | CAGR rule %.1f%% universe %.1f%% | maxDD rule %.1f%% universe %.1f%% | trades %d (%.0f/yr)"
              % (name, len(per), 100 * mean(rM), 100 * mean(rU), 100 * mean(exc), 100 * cg_m, 100 * cg_u, 100 * dd_m, 100 * dd_u, ops, ops / ((t_end - e0 + 1) / 252.0)))
        print("   excess by year: %s | turnover cost per month %.3f%% of the book"
              % ({y: round(100 * mean(v), 3) for y, v in sorted(yrs.items())}, 100 * mean([rm[k]["cost"] / rm[k]["pre"] for k in ks])))
        if which != "reserved":
            continue
        if name == "central":
            rnd = random.Random("%d-mom-boot" % B.SEED)
            boots = sorted(mean([rnd.choice(exc) for _ in exc]) for _ in range(REPS))
            lb = boots[int(ALPHA * REPS)]
            print("   bootstrap of months: %.2f%% one-sided lower bound of the mean excess %+.3f pts (needs > 0)" % (100 * (1 - ALPHA), 100 * lb))
            # gross returns per stock and period for the control and the drop-top-10 check
            gross = {}
            for k in per:
                e1, e2 = decs[k][1], decs[k + 1][1]
                g = {}
                for s in decs[k][2]:
                    if D.last[s] < e1:
                        continue
                    end = D.open(s, e2) if D.last[s] >= e2 else D.cf[s][D.last[s]]
                    g[s] = end / D.open(s, e1) - 1.0
                gross[k] = g
            gx = []
            for k in per:
                top = [s for s in pick_m[k] if s in gross[k]]
                gx.append(mean([gross[k][s] for s in top]) - mean(list(gross[k].values())))
            rule_gx = mean(gx)
            rnd = random.Random("%d-mom-ctrl" % B.SEED)
            worse = 0
            pools = {k: (list(gross[k].values()), len(pick_m[k]), mean(list(gross[k].values()))) for k in per}
            for _ in range(REPS):
                tot = 0.0
                for k in per:
                    vals, n, mu = pools[k]
                    tot += mean(rnd.sample(vals, n)) - mu
                worse += tot / len(per) < rule_gx
            print("   control: gross mean excess of the rule %+.3f pts beats %.1f%% of %d random baskets (needs >= %.2f%%)" % (100 * rule_gx, 100.0 * worse / REPS, REPS, 100 * (1 - ALPHA)))
            contrib = {}
            for k in per:
                for s in pick_m[k]:
                    if s in gross[k]:
                        contrib[s] = contrib.get(s, 0.0) + gross[k][s] / max(1, len(pick_m[k]))
            top10 = set(sorted(contrib, key=contrib.get, reverse=True)[:10])
            ex2 = []
            for x, k in zip(exc, per):
                nm = max(1, len(pick_m[k]))
                nu = max(1, len(gross[k]))
                rem_m = sum(gross[k][s] / nm for s in pick_m[k] if s in top10 and s in gross[k])
                rem_u = sum(gross[k][s] / nu for s in gross[k] if s in top10)
                ex2.append(x - rem_m + rem_u)
            print("   without the 10 biggest contributors %s: mean excess %+.3f pts (needs > 0)" % (sorted(top10), 100 * mean(ex2)))
    if which == "reserved":
        eqm, rm, equ, ru = res["central"]
        per = [k for k in ks if k + 1 <= ke]
        rM = [rm[k + 1]["after"] / rm[k]["after"] - 1 for k in per]
        print("objective level: mean monthly net %.2f%% (needs >= 3%%), maxDD %.1f%% (needs <= 15%%)" % (100 * sum(rM) / len(rM), 100 * dd_central))


if __name__ == "__main__":
    if sys.argv[1] == "fetch":
        fetch(sys.argv[2], sys.argv[3])
    else:
        report(sys.argv[2], sys.argv[3], sys.argv[1])
