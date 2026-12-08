"""52-week-high rule (docs/prereg-maximo-52-semanas.md): the momentum simulator with another ranking signal and N=3.

    python3 backtest/high52.py design|reserved DIR PITDIR      # same data and arguments as momentum.py
H = last close of the month / highest close of the last 252 sessions; the top 10 % of eligible stocks is bought.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import momentum as MO  # noqa: E402


def high_ratio(D, s, m):
    return D.cf[s][m] / max(c for c in D.cf[s][m - 251:m + 1] if c is not None)


MO.SIGNAL = high_ratio
MO.ALPHA = 0.05 / 3

if __name__ == "__main__":
    MO.report(sys.argv[2], sys.argv[3], sys.argv[1])
