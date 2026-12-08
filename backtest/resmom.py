"""Residual momentum (docs/prereg-momentum-residual.md): the momentum simulator ranked by Fama-French 3-factor residuals. Stdlib only.

    python3 backtest/resmom.py design|reserved DIR PITDIR FFZIP   # DIR, PITDIR as in momentum.py; FFZIP = F-F_Research_Data_Factors_CSV.zip (text is read, nothing is executed)
Signal at month t: regress the stock's 36 monthly returns of months t-37..t-2 (minus RF) on Mkt-RF, SMB, HML; signal = sum of the
residuals of months t-12..t-2 / standard deviation of the 36 residuals. Missing month or no factor = not eligible.
"""
import math
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import momentum as MO  # noqa: E402

FACT = {}
_cache = {}


def load_factors(path):
    z = zipfile.ZipFile(path)
    for line in z.read(z.namelist()[0]).decode("latin-1").splitlines():
        f = [x.strip() for x in line.split(",")]
        if len(f) == 5 and len(f[0]) == 6 and f[0].isdigit():
            FACT[f[0]] = [float(x) / 100.0 for x in f[1:]]          # Mkt-RF, SMB, HML, RF


def solve(X, y):
    """Least squares by the normal equations (4 unknowns), Gaussian elimination with pivoting."""
    n = len(X[0])
    A = [[sum(r[i] * r[j] for r in X) for j in range(n)] + [sum(r[i] * v for r, v in zip(X, y))] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(A[r][c]))
        if abs(A[p][c]) < 1e-14:
            return None
        A[c], A[p] = A[p], A[c]
        for r in range(n):
            if r != c:
                f = A[r][c] / A[c][c]
                A[r] = [a - f * b for a, b in zip(A[r], A[c])]
    return [A[i][n] / A[i][i] for i in range(n)]


def residual_signal(D, s, m):
    if "yms" not in _cache:
        last = {}
        for i, d in enumerate(D.dates):
            last[d[:7].replace("-", "")] = i
        _cache["yms"] = sorted(last)
        _cache["mend"] = last
    yms, mend = _cache["yms"], _cache["mend"]
    k = yms.index(D.dates[m][:7].replace("-", ""))
    if k < 38:
        return None
    cf = D.cf[s]
    months = yms[k - 38:k - 1]                                   # t-38 .. t-2: 37 month-end closes -> 36 returns
    closes = [cf[mend[ym]] for ym in months]
    if any(c is None for c in closes) or any(ym not in FACT for ym in months):
        return None
    X, y = [], []
    for ym, c0, c1 in zip(months[1:], closes, closes[1:]):
        f = FACT[ym]
        X.append([1.0, f[0], f[1], f[2]])
        y.append(c1 / c0 - 1.0 - f[3])
    b = solve(X, y)
    if b is None:
        return None
    e = [v - sum(bi * xi for bi, xi in zip(b, r)) for r, v in zip(X, y)]
    sd = math.sqrt(sum(x * x for x in e) / (len(e) - 1))
    return sum(e[-11:]) / sd if sd > 0 else None                 # months t-12 .. t-2


MO.SIGNAL = residual_signal
MO.ALPHA = 0.05 / 4

if __name__ == "__main__":
    load_factors(sys.argv[4])
    MO.report(sys.argv[2], sys.argv[3], sys.argv[1])
