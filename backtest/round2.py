"""Round 2 of the backtest (docs/backtest-orb-ronda2.md, pre-registered): a risk filter and a no-target exit.

    python3 backtest/round2.py TRADES.json.gz [REPORT.json]     # TRADES from `run.py build`

Judged on U50 (the 50 symbols that are not the bot's), consistency on U10. Offline, read-only, stdlib only.
"""
import gzip
import json
import sys

import run as B

MIN_N = 1000
YEARS = (2016, 2026)
POS_YEARS = 7
# name -> (trade table, relative-volume floor, minimum risk in % of the entry price)
VARIANTS = {"F07": ("A15_2R", None, 0.7), "F10": ("A15_2R", None, 1.0), "G": ("A15_N", None, None),
            "FG07": ("A15_N", None, 0.7), "FG10": ("A15_N", None, 1.0), "CFG10": ("B5_N", 1, 1.0)}
TESTED_BEFORE = 9


def select(doc, table, rv_min, min_risk, symbols):
    rows = [t for t in doc["trades"][table] if t["sym"] in symbols]
    if min_risk is not None:
        rows = [t for t in rows if t["risk"] / t["entry"] * 100 >= min_risk]
    return B.pick(rows, YEARS, rv_min)


def judge(u50, u10):
    """The four pre-registered conditions (and the 1,000-trade floor). -> (verdict, details)."""
    s = B.stats(u50, 0.02)
    if s["n"] < MIN_N:
        return "no concluyente", {}
    ci = B.bootstrap(u50, 0.02, tail=0.005)
    pos = sum(1 for _, (n, m) in s["by_year"].items() if m > 0)
    m10 = B.stats(u10, 0.02).get("mean_R") if u10 else None
    ok = s["mean_R"] > 0 and ci[0] > 0 and pos >= POS_YEARS and m10 is not None and m10 > 0
    return ("CUMPLE" if ok else "no cumple"), {"ci99": ci, "years_positive": pos, "u10_mean_R": m10}


def report(doc):
    u10 = set(B.U10)
    u50 = set(doc["symbols"]) - u10
    out = {"tested_in_total": TESTED_BEFORE + len(VARIANTS), "variants": {}}
    for name, (table, rv, risk) in VARIANTS.items():
        a, b = select(doc, table, rv, risk, u50), select(doc, table, rv, risk, u10)
        verdict, det = judge(a, b)
        out["variants"][name] = {"verdict": verdict, "u50": B.stats(a, 0.02), "u10": B.stats(b, 0.02),
                                 "u50_gross_R": B.stats(a, 0.0).get("mean_R"), **det}
    out["any_pass"] = [k for k, v in out["variants"].items() if v["verdict"] == "CUMPLE"]
    return out


if __name__ == "__main__":
    with gzip.open(sys.argv[1], "rt", encoding="utf-8") as fh:
        rep = report(json.load(fh))
    if len(sys.argv) > 2:
        open(sys.argv[2], "w", encoding="utf-8").write(json.dumps(rep, indent=1))
    print(json.dumps({k: v for k, v in rep.items() if k != "variants"}))
    for k, v in rep["variants"].items():
        print(k, v["verdict"], "U50 n", v["u50"].get("n"), "R", v["u50"].get("mean_R"), "bruto", v["u50_gross_R"],
              "ci99", v.get("ci99"), "años+", v.get("years_positive"), "| U10 n", v["u10"].get("n"), "R", v["u10"].get("mean_R"))
