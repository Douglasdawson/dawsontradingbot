"""Post-hoc sensitivity: net R with the measured entry cost as a percentage of price (docs/backtest-costes-reales.md).

    python3 backtest/costs_real.py DIR      # DIR holds trades.json.gz (round 1) and trades3.json.gz (round 3), built by run.py / round3.py

Model and bands were fixed in the doc before this ran. It first reproduces the published 0/1/2/5 cent columns (assert) so a
changed cost formula cannot slip in unnoticed. Counts for no criterion.
"""
import gzip
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run as B  # noqa: E402
import round3 as R3  # noqa: E402

COMM = 0.0035
SCEN = {"sin coste": (0.0, 0.0, 0.0), "bajo": (0.00035, 0.0001, COMM), "central": (0.0007, 0.0002, COMM), "alto": (0.0014, 0.0004, COMM)}


def rnet(t, pe, px, c):
    return ((t["exit"] - t["entry"]) - pe * t["entry"] - px * t["exit"] - 2 * c) / t["risk"]


def boot(rows, f, n=10000, seed=B.SEED):
    by = {}
    for t in rows:
        by.setdefault(t["date"], []).append(f(t))
    days = [(sum(v), len(v)) for v in by.values()]
    rnd, k, means = random.Random(seed), len(days), []
    for _ in range(n):
        s = m = 0
        for _ in range(k):
            a, b = days[int(rnd.random() * k)]
            s, m = s + a, m + b
        means.append(s / m)
    means.sort()
    return round(means[int(0.025 * n)], 3), round(means[int(0.975 * n)], 3)


def report(name, rows):
    print(name, "n", len(rows))
    for sc, (pe, px, c) in SCEN.items():
        def f(t):
            return rnet(t, pe, px, c)
        rs = [f(t) for t in rows]
        yrs = {}
        for t, r in zip(rows, rs):
            yrs.setdefault(t["date"][:4], []).append(r)
        pos = sum(1 for v in yrs.values() if sum(v) / len(v) > 0)
        print("  %-9s R medio %+.3f  IC95 %s  anios+ %d/%d" % (sc, sum(rs) / len(rs), boot(rows, f), pos, len(yrs)))


def main(datadir):
    with gzip.open(os.path.join(datadir, "trades.json.gz"), "rt", encoding="utf-8") as fh:
        d1 = json.load(fh)
    with gzip.open(os.path.join(datadir, "trades3.json.gz"), "rt", encoding="utf-8") as fh:
        d3 = json.load(fh)
    a = B.rows_of(d1, "A15_2R_u10", None, None, (2016, 2026))
    got = [B.stats(a, s)["mean_R"] for s in B.SLIPS]
    assert got == [0.025, -0.005, -0.035, -0.125], "round 1 columns changed: %s" % got
    keep = R3.top_set(d3["elig"])
    h3 = R3.select(d3, "H3", keep)
    got = [B.stats(h3, s + R3.COMMISSION)["mean_R"] for s in R3.SLIPS]
    assert got == [-0.006, -0.064, -0.122, -0.296], "round 3 columns changed: %s" % got
    report("A (ronda 1, regla en vivo, 10 valores)", a)
    report("H3 (ronda 3, 250 valores)", h3)
    report("H4 (ronda 3, 250 valores)", R3.select(d3, "H4", keep))


if __name__ == "__main__":
    main(sys.argv[1])
