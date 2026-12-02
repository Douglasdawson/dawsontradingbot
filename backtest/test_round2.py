"""round2.py: the risk filter and the four pre-registered conditions. No network."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import round2 as R2                 # noqa: E402


def t(date, sym, risk, exit=102.0, entry=100.0):
    return {"date": date, "sym": sym, "entry": entry, "exit": exit, "risk": risk, "shares": 10, "outcome": "close", "rv": 1.5}


def day(i):
    return "%d-%02d-%02d" % (2016 + i // 28, i // 2 % 12 + 1, i % 28 + 1)


class RiskFilter(unittest.TestCase):
    DOC = {"symbols": {"AAPL": 1, "TSLA": 1}, "trades": {"A15_2R": [t("2020-01-02", "AAPL", 0.5), t("2020-01-03", "AAPL", 0.8),
                                                                    t("2020-01-03", "AAPL", 1.2), t("2020-01-03", "TSLA", 1.2)]}}

    def test_risk_percent_is_of_the_entry_price(self):
        got = R2.select(self.DOC, "A15_2R", None, 0.7, {"AAPL"})
        self.assertEqual([r["risk"] for r in got], [0.8, 1.2])
        self.assertEqual(len(R2.select(self.DOC, "A15_2R", None, 1.0, {"AAPL"})), 1)
        self.assertEqual(len(R2.select(self.DOC, "A15_2R", None, None, {"TSLA"})), 1)


class FourConditions(unittest.TestCase):
    def rows(self, n, exit):
        return [t(day(i), "AAPL", 1.0, exit=exit) for i in range(n)]

    def test_too_few_trades_is_not_conclusive(self):
        self.assertEqual(R2.judge(self.rows(200, 102.0), self.rows(50, 102.0))[0], "no concluyente")

    def test_a_clear_edge_everywhere_passes(self):
        v, det = R2.judge(self.rows(1200, 102.0), self.rows(100, 102.0))
        self.assertEqual(v, "CUMPLE")
        self.assertGreater(det["ci99"][0], 0)

    def test_losing_in_u10_fails_even_if_u50_wins(self):
        self.assertEqual(R2.judge(self.rows(1200, 102.0), self.rows(100, 98.0))[0], "no cumple")

    def test_a_loss_fails(self):
        self.assertEqual(R2.judge(self.rows(1200, 99.0), self.rows(100, 102.0))[0], "no cumple")


if __name__ == "__main__":
    unittest.main()
