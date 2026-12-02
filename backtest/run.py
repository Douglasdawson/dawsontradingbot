"""Backtest of the opening-range breakout on 10 years of 5-minute bars (see docs/backtest-orb.md, pre-registered).

    python3 backtest/run.py build DATADIR OUTFILE [--shuffle]    # every trade of every config -> OUTFILE (json.gz)
    python3 backtest/run.py report OUTFILE [REPORT.json]          # the nine pre-registered variants and the verdict

Reuses the bot's own rule: trader-entry's `evaluate` for the trigger, trader-budget's `shares_for` for the size and
forward/runner.py's `settle` for the result. Offline, read-only, stdlib only. Never imports anything that can send an order.
"""
import calendar
import datetime
import gzip
import json
import math
import os
import random
import sys
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "forward"))
sys.path.insert(0, os.path.join(ROOT, "tests"))

import runner as R                      # noqa: E402
from _load import load                  # noqa: E402

E = R.E
SZ = load("trader-budget", "size")
CFG = os.path.join(ROOT, "forward", "config.json")
U10 = "TSLA NVDA META GOOGL ORCL JPM XOM COST AMD NFLX".split()
STEP, N_BARS = 300, 78
SLIPS = (0.0, 0.01, 0.02, 0.05)
CENT = Decimal("0.01")
# config name -> (opening range minutes, first entry, target in R or None for "no target", universe)
CONFIGS = {"A15_2R": (15, "09:45", 2, "all"), "A15_1R": (15, "09:45", 1, "all"), "A15_N": (15, "09:45", None, "all"),
           "B5_2R": (5, "09:35", 2, "all"), "B5_1R": (5, "09:35", 1, "all"), "B5_N": (5, "09:35", None, "all")}
SEL = (2016, 2021)
VAL = (2022, 2026)
SEED = 20261202
MIN_SEL_TRADES = 300


# ---------------------------------------------------------------- one symbol-day

def day_chart(sym, bars):
    return {"symbol": sym, "meta": {}, "bars": bars, "prev_close": None, "data_time": None}


def plan(oh, ol, entry, target_r):
    """trader-exit's default plan in exact cents: stop = range midpoint rounded down, target = entry + R x risk.
    -> (stop, target) or None when the plan would be refused (stop not under the entry, or risk under 0.05 % of the price)."""
    e, h, lo = Decimal(repr(entry)), Decimal(repr(oh)), Decimal(repr(ol))
    if h <= lo:
        return None
    stop = ((h + lo) / 2).quantize(CENT, rounding=ROUND_FLOOR)
    risk = e - stop
    if stop >= e or stop <= 0 or risk < e * Decimal("0.05") / 100:
        return None
    target = (e + target_r * risk).quantize(CENT, rounding=ROUND_HALF_UP) if target_r else e * 1000
    return stop, target


def size(cfg, risk, entry):
    """Whole shares inside every limit the bot applies (max loss, position cap, max order, cash)."""
    budget = cfg["budget"]
    avail = budget - budget * cfg["cash_buffer_pct"] / 100.0
    return min(SZ.shares_for(cfg["max_loss_per_trade_usd"], risk),
               SZ.shares_for(budget * cfg["max_position_pct"] / 100.0, entry),
               SZ.shares_for(cfg["max_order_usd"], entry), SZ.shares_for(avail, entry))


def setup(sym, day, bars, or_min, before, target_r, cfg):
    """The bot's chain up to the order: trigger -> plan -> size. -> dict, or None when nothing would have been bought."""
    cfg = dict(cfg, no_entries_before=before)
    close = E.session(day)[1]
    now = E.eastern_to_utc(datetime.datetime.combine(day, close) + datetime.timedelta(minutes=20))
    res = E.evaluate(day_chart(sym, bars), now, or_minutes=or_min, cfg=cfg)
    if res["status"] != "triggered":
        return None
    trig, rng = res["trigger"], res["opening_range"]
    p = plan(rng["high"], rng["low"], trig["price"], target_r)
    if not p:
        return None
    e = float(Decimal(repr(trig["price"])))
    risk = e - float(p[0])
    shares = size(cfg, risk, e)
    if shares < 1:
        return None
    return {"entry": e, "stop": float(p[0]), "target": float(p[1]), "risk": risk, "shares": shares, "entry_bar": trig["bar_index"]}


def trade(sym, day, bars, open_ts, or_min, before, target_r, cfg):
    """setup() settled bar by bar like the runner does -> one trade dict, or None."""
    s = setup(sym, day, bars, or_min, before, target_r, cfg)
    if not s:
        return None
    row = dict(s, last_slot=R.until_for(day, cfg.get("flat_by", "15:55"))[1])
    out = R.settle(row, {(b["t"] - open_ts) // STEP: b for b in bars})
    if not out:
        return None
    return {"date": day.isoformat(), "sym": sym, "slot": s["entry_bar"], "entry": s["entry"], "stop": s["stop"],
            "risk": round(s["risk"], 4), "shares": s["shares"], "outcome": out["outcome"], "exit": out["exit_price"]}


def sessions(cols):
    """Per day with all 78 regular bars: (date, open_ts, bars). The UTC day equals the New York date for these hours."""
    days = {}
    for i, t in enumerate(cols["t"]):
        days.setdefault(t // 86400, []).append(i)
    for d in sorted(days):
        day = datetime.date(1970, 1, 1) + datetime.timedelta(days=d)
        ok, _ = E.trading_day(day)
        if not ok or E.session(day)[1] != E.CLOSE:
            continue
        open_ts = calendar.timegm(E.eastern_to_utc(datetime.datetime.combine(day, datetime.time(9, 30))).timetuple())
        bars = {}
        for i in days[d]:
            t = cols["t"][i]
            if open_ts <= t < open_ts + N_BARS * STEP and t % STEP == 0:
                bars[(t - open_ts) // STEP] = {"t": t, "o": cols["o"][i], "h": cols["h"][i], "l": cols["l"][i],
                                              "c": cols["c"][i], "v": int(cols["v"][i])}
        if len(bars) == N_BARS:
            yield day, open_ts, [bars[k] for k in range(N_BARS)]


def rel_volumes(days):
    """date -> the first 5-minute bar's volume over its mean in the 14 sessions before it. Missing when there are fewer
    than 14 sessions, or when a close-to-open jump above 35 % (a split smells like that) falls inside the window or today."""
    out, hist, jumps, prev_close = {}, [], [], None
    for day, _, bars in days:
        jump = prev_close is not None and abs(bars[0]["o"] / prev_close - 1) > 0.35
        jumps.append(jump)
        v0 = bars[0]["v"]
        if len(hist) >= 14 and not any(jumps[-15:]):
            avg = sum(hist[-14:]) / 14.0
            out[day.isoformat()] = round(v0 / avg, 3) if avg else None
        hist.append(v0)
        prev_close = bars[-1]["c"]
    return out


def shuffled(bars, rnd):
    """Same day with its 5-minute returns mixed up: a random walk with the day's own volatility (the control)."""
    rets = [bars[i]["c"] / (bars[i - 1]["c"] if i else bars[0]["o"]) for i in range(len(bars))]
    rnd.shuffle(rets)
    out, prev = [], bars[0]["o"]
    for b, r in zip(bars, rets):
        c = prev * r
        up, dn = (b["h"] - max(b["o"], b["c"])) / b["c"], (min(b["o"], b["c"]) - b["l"]) / b["c"]
        out.append({"t": b["t"], "o": prev, "c": c, "h": max(prev, c) * (1 + up), "l": min(prev, c) * (1 - dn), "v": b["v"]})
        prev = c
    return out


def work(args):
    """One symbol: every config's trades plus the relative volume of each of its sessions."""
    path, shuffle = args
    sym = os.path.basename(path).split(".")[0]
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        cols = json.load(fh)
    days = list(sessions(cols))
    with open(CFG, encoding="utf-8") as fh:
        cfg = json.load(fh)
    rnd = random.Random("%d-%s" % (SEED, sym))
    use = list(days)
    if shuffle:
        use = [(d, o, shuffled(b, rnd)) for d, o, b in days]
    rv = rel_volumes(days)
    trades = {k: [] for k in CONFIGS}
    for day, open_ts, bars in use:
        for name, (orm, before, tr, uni) in CONFIGS.items():
            if uni == "u10" and sym not in U10:
                continue
            t = trade(sym, day, bars, open_ts, orm, before, tr, cfg)
            if t:
                t["rv"] = rv.get(t["date"])
                trades[name].append(t)
    return sym, len(days), trades


def build(datadir, outfile, shuffle=False):
    files = sorted(os.path.join(datadir, f) for f in os.listdir(datadir) if f.endswith(".json.gz"))
    with Pool(max(1, (os.cpu_count() or 2) - 1)) as pool:
        got = pool.map(work, [(f, shuffle) for f in files])
    doc = {"symbols": {s: n for s, n, _ in got}, "shuffle": shuffle, "trades": {k: [] for k in CONFIGS}}
    for _, _, tr in got:
        for k, v in tr.items():
            doc["trades"][k] += v
    with gzip.open(outfile, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    return doc


# ---------------------------------------------------------------- statistics

def net(t, slip):
    """(R, dollars) after paying `slip` dollars a share on each side of the trade."""
    per = t["exit"] - t["entry"] - 2 * slip
    return per / t["risk"], per * t["shares"]


def pick(trades, years, rv_min=None, top=None):
    """The pre-registered selections: a year window, a relative-volume floor, and the best `top` by relative volume per day."""
    rows = [t for t in trades if years[0] <= int(t["date"][:4]) <= years[1]]
    if rv_min is not None:
        rows = [t for t in rows if t.get("rv") is not None and t["rv"] >= rv_min]
    if top:
        by = {}
        for t in rows:
            by.setdefault(t["date"], []).append(t)
        rows = [t for d in sorted(by) for t in sorted(by[d], key=lambda x: (-x["rv"], x["sym"]))[:top]]
    return sorted(rows, key=lambda t: (t["date"], t["sym"]))


def bootstrap(rows, slip, n=10000, seed=SEED, tail=0.025):
    """(1 - 2 x tail) interval, 95 % by default, of the mean R, resampling whole DAYS (the breakouts of one day move together)."""
    by = {}
    for t in rows:
        by.setdefault(t["date"], []).append(net(t, slip)[0])
    days = [(sum(v), len(v)) for v in by.values()]
    if not days:
        return None
    rnd, k, means = random.Random(seed), len(days), []
    for _ in range(n):
        s = m = 0
        for _ in range(k):
            a, b = days[int(rnd.random() * k)]
            s, m = s + a, m + b
        means.append(s / m if m else 0.0)
    means.sort()
    return round(means[int(tail * n)], 3), round(means[int((1 - tail) * n)], 3)


def stats(rows, slip=0.02, ci=False):
    n = len(rows)
    if not n:
        return {"n": 0}
    rs = [net(t, slip) for t in rows]
    wins = sum(d for _, d in rs if d > 0)
    loss = -sum(d for _, d in rs if d < 0)
    eq = peak = dd = 0.0
    for _, d in rs:
        eq += d
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    years = {}
    for t, (r, _) in zip(rows, rs):
        years.setdefault(t["date"][:4], []).append(r)
    out = {"n": n, "hit": round(100.0 * sum(1 for t in rows if t["outcome"] == "target") / n, 1),
           "mean_R": round(sum(r for r, _ in rs) / n, 3), "usd": round(sum(d for _, d in rs) / n, 2),
           "pf": round(wins / loss, 2) if loss else None, "max_dd": round(dd, 0), "total": round(eq, 0),
           "by_year": {y: [len(v), round(sum(v) / len(v), 3)] for y, v in sorted(years.items())}}
    if ci:
        out["ci95"] = bootstrap(rows, slip)
    return out


def variants():
    """name -> (config, rv floor, top N). Declared in docs/backtest-orb.md; E is built after the selection."""
    return {"A": ("A15_2R_u10", None, None), "B": ("B5_2R_u10", None, None), "C1": ("B5_2R_u10", 1, None),
            "C2": ("B5_2R_u10", 2, None), "D5": ("B5_2R", 1, 5), "D10": ("B5_2R", 1, 10), "D20": ("B5_2R", 1, 20)}


def rows_of(doc, cfgname, rv_min, top, years):
    base, u10 = cfgname, cfgname.endswith("_u10")
    if u10:
        base = cfgname[:-4]
    trades = doc["trades"][base]
    if u10:
        trades = [t for t in trades if t["sym"] in U10]
    return pick(trades, years, rv_min, top)


def report(doc):
    out = {"symbols": len(doc["symbols"]), "shuffle": doc.get("shuffle"), "variants": {}, "slip_sensitivity": {}}
    vs = variants()
    sel = {}
    for name, (c, rv, top) in vs.items():
        s = stats(rows_of(doc, c, rv, top, SEL), 0.02)
        val = stats(rows_of(doc, c, rv, top, VAL), 0.02, ci=True)
        allr = rows_of(doc, c, rv, top, (2016, 2026))
        yrs = stats(allr, 0.02)["by_year"] if allr else {}
        pos = sum(1 for y, (n, m) in yrs.items() if 2020 <= int(y) <= 2026 and m > 0)
        passed = bool(val.get("n") and val["mean_R"] > 0 and val.get("ci95") and val["ci95"][0] > 0 and pos >= 5)
        out["variants"][name] = {"selection": s, "validation": val, "years_positive_2020_2026": pos, "passes": passed}
        sel[name] = s
        out["slip_sensitivity"][name] = {str(sl): stats(allr, sl)["mean_R"] if allr else None for sl in SLIPS}
    ok = {k: v for k, v in sel.items() if v.get("n", 0) >= MIN_SEL_TRADES}
    best = max(ok, key=lambda k: ok[k]["mean_R"]) if ok else None
    out["best_in_selection"] = best
    if best:
        c, rv, top = vs[best]
        for tag, cfgname in (("E1R", c.replace("2R", "1R")), ("EN", c.replace("2R", "N"))):
            s = stats(rows_of(doc, cfgname, rv, top, SEL), 0.02)
            val = stats(rows_of(doc, cfgname, rv, top, VAL), 0.02, ci=True)
            allr = rows_of(doc, cfgname, rv, top, (2016, 2026))
            yrs = stats(allr, 0.02)["by_year"] if allr else {}
            pos = sum(1 for y, (n, m) in yrs.items() if 2020 <= int(y) <= 2026 and m > 0)
            passed = bool(val.get("n") and val["mean_R"] > 0 and val.get("ci95") and val["ci95"][0] > 0 and pos >= 5)
            out["variants"][tag + "_on_" + best] = {"selection": s, "validation": val, "years_positive_2020_2026": pos, "passes": passed}
    out["n_variants"] = len(out["variants"])
    out["any_pass"] = [k for k, v in out["variants"].items() if v["passes"]]
    return out


def main(argv):
    if len(argv) >= 3 and argv[0] == "build":
        doc = build(argv[1], argv[2], "--shuffle" in argv)
        print("built:", {k: len(v) for k, v in doc["trades"].items()}, "symbols", len(doc["symbols"]))
    elif len(argv) >= 2 and argv[0] == "report":
        with gzip.open(argv[1], "rt", encoding="utf-8") as fh:
            rep = report(json.load(fh))
        text = json.dumps(rep, indent=1)
        if len(argv) > 2:
            open(argv[2], "w", encoding="utf-8").write(text)
        print(text)
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
