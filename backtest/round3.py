"""Round 3 of the backtest (docs/backtest-orb-ronda3.md, pre-registered): the 5-minute ORB on a wide universe,
the 20 stocks with the highest relative volume each day.

    python3 backtest/round3.py build DATADIR OUTFILE [--shuffle]   # trades of H1/H3/H4 on eligible days + the eligible list
    python3 backtest/round3.py report OUTFILE [REPORT.json]        # H1, H2, H3, H4 and the verdict

H1 is the reference study's rule (long and short, stop at 10 % of the 14-day ATR, out at the close), H2 its long side only,
H3/H4 the bot's rule with a 5-minute range (no target / 2R). Offline, read-only, stdlib only.
"""
import gzip
import json
import os
import random
import sys
from multiprocessing import Pool

import run as B

R = B.R
COMMISSION = 0.0035
TOP = 20
MIN_N = 1000
POS_YEARS = 7
SLIPS = (0.0, 0.01, 0.02, 0.05)
LAST_ENTRY_SLOT = 72                      # 15:30
ENTRY_BAR_STOP = "R3_OPTIMISTIC" not in os.environ   # pre-registered: True = the entry bar can stop the trade out (stop first)
MIN_OPEN, MIN_VOL, MIN_ATR, MIN_RV, STOP_ATR = 5.0, 1_000_000, 0.5, 1.0, 0.10


def day_stats(days):
    """date -> open, relative volume, 14-session ATR and average daily volume, all from the 14 sessions BEFORE the day.
    Missing when fewer than 14 sessions, or when a close-to-open jump above 35 % (a split smells like that) is in the window."""
    out, hist, jumps, prev_close = {}, [], [], None
    for day, _, bars in days:
        o = bars[0]["o"]
        jumps.append(prev_close is not None and abs(o / prev_close - 1) > 0.35)
        h, lo, c = max(b["h"] for b in bars), min(b["l"] for b in bars), bars[-1]["c"]
        tr = h - lo if prev_close is None else max(h - lo, abs(h - prev_close), abs(lo - prev_close))
        if len(hist) >= 14 and not any(jumps[-15:]):
            w = hist[-14:]
            avg0 = sum(x[0] for x in w) / 14.0
            out[day.isoformat()] = {"open": o, "rv": bars[0]["v"] / avg0 if avg0 else None,
                                    "atr": sum(x[2] for x in w) / 14.0, "vol": sum(x[1] for x in w) / 14.0}
        hist.append((bars[0]["v"], sum(b["v"] for b in bars), tr))
        prev_close = c
    return out


def eligible(s):
    """The reference study's daily filters."""
    return bool(s and s["rv"] is not None and s["open"] > MIN_OPEN and s["vol"] >= MIN_VOL and s["atr"] >= MIN_ATR and s["rv"] >= MIN_RV)


def ref_trade(day, bars, atr, sides=(1, -1)):
    """H1/H2: the first 5-minute bar sets the side (up bar = long, down bar = short) and the range; a stop order at its high
    (low) fills at the worse of that level and the open of the bar that breaks it; stop at STOP_ATR x ATR from the fill (stop
    first when the same bar touches it); out at the close of the flat-by bar. -> trade dict or None."""
    b0 = bars[0]
    side = 1 if b0["c"] > b0["o"] else -1 if b0["c"] < b0["o"] else 0
    if side not in sides:
        return None
    last = R.until_for(day, "15:55")[1]
    for k in range(1, min(LAST_ENTRY_SLOT, last) + 1):
        b = bars[k]
        if side == 1 and b["h"] > b0["h"]:
            entry = max(b0["h"], b["o"])
        elif side == -1 and b["l"] < b0["l"]:
            entry = min(b0["l"], b["o"])
        else:
            continue
        risk = STOP_ATR * atr
        stop = entry - side * risk
        for j in range(k if ENTRY_BAR_STOP else k + 1, last + 1):
            x = bars[j]
            if side * (stop - (x["l"] if side == 1 else x["h"])) >= 0:       # the bar reaches the stop
                gap = side * (x["o"] - stop) < 0 and j > k
                return {"side": side, "entry": entry, "exit": x["o"] if gap else stop, "risk": risk, "outcome": "stop"}
        return {"side": side, "entry": entry, "exit": bars[last]["c"], "risk": risk, "outcome": "close"}
    return None


def work(args):
    path, shuffle = args
    sym = os.path.basename(path).split(".")[0]
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        cols = json.load(fh)
    days = list(B.sessions(cols))
    st = day_stats(days)
    with open(B.CFG, encoding="utf-8") as fh:
        cfg = json.load(fh)
    rnd = random.Random("%d-%s" % (B.SEED, sym))
    elig, trades = [], {"H1": [], "H3": [], "H4": []}
    for day, open_ts, bars in days:
        s = st.get(day.isoformat())
        if not eligible(s):
            continue
        elig.append([day.isoformat(), round(s["rv"], 3)])
        use = B.shuffled(bars, rnd) if shuffle else bars
        base = {"date": day.isoformat(), "sym": sym, "rv": round(s["rv"], 3)}
        t = ref_trade(day, use, s["atr"])
        if t:
            trades["H1"].append(dict(base, **t))
        for name, target in (("H3", None), ("H4", 2)):
            t = B.trade(sym, day, use, open_ts, 5, "09:35", target, cfg)
            if t:
                trades[name].append(dict(base, side=1, entry=t["entry"], exit=t["exit"], risk=t["risk"], outcome=t["outcome"]))
    return sym, len(days), elig, trades


def build(datadir, outfile, shuffle=False):
    files = sorted(os.path.join(datadir, f) for f in os.listdir(datadir) if f.endswith(".json.gz"))
    with Pool(max(1, (os.cpu_count() or 2) - 1)) as pool:
        got = pool.map(work, [(f, shuffle) for f in files])
    doc = {"symbols": {s: n for s, n, _, _ in got}, "shuffle": shuffle, "elig": {}, "trades": {"H1": [], "H3": [], "H4": []}}
    for sym, _, elig, tr in got:
        for d, rv in elig:
            doc["elig"].setdefault(d, []).append([sym, rv])
        for k, v in tr.items():
            doc["trades"][k] += v
    with gzip.open(outfile, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    return doc


# ---------------------------------------------------------------- statistics

def top_set(elig, top=TOP):
    """(date, symbol) of the `top` highest relative volumes among ALL eligible symbols of the day, whether or not they trade."""
    keep = set()
    for d, rows in elig.items():
        for sym, _ in sorted(rows, key=lambda r: (-r[1], r[0]))[:top]:
            keep.add((d, sym))
    return keep


def as_long(t):
    """A long-looking copy, so run.py's statistics apply to shorts too: exit moved to entry + side x (exit - entry)."""
    return dict(t, exit=t["entry"] + t["side"] * (t["exit"] - t["entry"]), shares=1)


def select(doc, name, keep, side=None):
    rows = [as_long(t) for t in doc["trades"][name] if (t["date"], t["sym"]) in keep and (side is None or t["side"] == side)]
    return sorted(rows, key=lambda t: (t["date"], t["sym"]))


def judge(rows):
    """The four pre-registered conditions at 2 cents (+ commission). -> (verdict, details)."""
    cost = 0.02 + COMMISSION
    s = B.stats(rows, cost)
    if s["n"] < MIN_N:
        return "no concluyente", {}
    ci = B.bootstrap(rows, cost, tail=0.005)
    pos = sum(1 for _, (n, m) in s["by_year"].items() if m > 0)
    ok = s["mean_R"] > 0 and ci[0] > 0 and pos >= POS_YEARS
    return ("CUMPLE" if ok else "no cumple"), {"ci99": ci, "years_positive": pos, "years": len(s["by_year"])}


def report(doc):
    keep = top_set(doc["elig"])
    out = {"symbols": len(doc["symbols"]), "shuffle": doc.get("shuffle"), "tested_in_total": 19, "variants": {}}
    for name, (tab, side) in {"H1": ("H1", None), "H2": ("H1", 1), "H3": ("H3", None), "H4": ("H4", None)}.items():
        rows = select(doc, tab, keep, side)
        verdict, det = judge(rows)
        out["variants"][name] = {"verdict": verdict, "stats": B.stats(rows, 0.02 + COMMISSION),
                                 "mean_R_by_slip_cents": {str(int(sl * 100)): B.stats(rows, sl + COMMISSION).get("mean_R") for sl in SLIPS},
                                 "median_risk_pct": round(sorted(t["risk"] / t["entry"] * 100 for t in rows)[len(rows) // 2], 2) if rows else None,
                                 **det}
    out["any_pass"] = [k for k, v in out["variants"].items() if v["verdict"] == "CUMPLE"]
    return out


def main(argv):
    if len(argv) >= 3 and argv[0] == "build":
        if "--optimistic" in argv:                                    # sensitivity only, not part of the criterion; env so Pool workers see it
            os.environ["R3_OPTIMISTIC"] = "1"
        doc = build(argv[1], argv[2], "--shuffle" in argv)
        print("built:", {k: len(v) for k, v in doc["trades"].items()}, "symbols", len(doc["symbols"]), "eligible days", sum(len(v) for v in doc["elig"].values()))
    elif len(argv) >= 2 and argv[0] == "report":
        with gzip.open(argv[1], "rt", encoding="utf-8") as fh:
            rep = report(json.load(fh))
        if len(argv) > 2:
            open(argv[2], "w", encoding="utf-8").write(json.dumps(rep, indent=1))
        print(json.dumps({k: v for k, v in rep.items() if k != "variants"}))
        for k, v in rep["variants"].items():
            s = v["stats"]
            print(k, v["verdict"], "n", s.get("n"), "R", s.get("mean_R"), "por céntimo", v["mean_R_by_slip_cents"], "ci99", v.get("ci99"),
                  "años+", v.get("years_positive"), "/", v.get("years"), "riesgo mediano %", v["median_risk_pct"])
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
