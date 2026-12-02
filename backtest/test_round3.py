"""round3.py: the reference rule (long and short), the daily filters, the top-20 over ALL eligible symbols, the verdict. No network."""
import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import round3 as R3                 # noqa: E402
import run as B                     # noqa: E402

DAY = datetime.date(2026, 10, 19)


def bar(o, h, l, c, v=1000, i=0):
    return {"t": 1792416600 + 300 * i, "o": o, "h": h, "l": l, "c": c, "v": v}


def flat_day(first, level=100.3):
    """78 bars: the given first bar, then flat bars at `level`."""
    return [first] + [bar(level, level + 0.05, level - 0.05, level, i=i) for i in range(1, 78)]


class ReferenceRule(unittest.TestCase):
    def test_long_breaks_the_high_and_closes_the_day(self):
        bars = flat_day(bar(100.0, 100.6, 99.9, 100.5), level=100.5)
        bars[3] = bar(100.5, 101.0, 100.45, 100.9, i=3)
        for i in range(4, 78):
            bars[i] = bar(100.8, 100.85, 100.75, 100.8, i=i)
        t = R3.ref_trade(DAY, bars, 2.0)
        self.assertEqual((t["side"], t["entry"], round(t["risk"], 6), t["outcome"]), (1, 100.6, 0.2, "close"))
        self.assertEqual(t["exit"], bars[R3.R.until_for(DAY, "15:55")[1]]["c"])

    def test_stop_first_when_the_breakout_bar_reaches_it(self):
        bars = flat_day(bar(100.0, 100.6, 99.9, 100.5))
        bars[3] = bar(100.3, 101.0, 100.3, 100.9, i=3)               # low 100.3 is under the 100.4 stop
        t = R3.ref_trade(DAY, bars, 2.0)
        self.assertEqual((t["outcome"], round(t["exit"], 6)), ("stop", 100.4))

    def test_gap_over_the_high_fills_at_the_open(self):
        bars = flat_day(bar(100.0, 100.6, 99.9, 100.5))
        bars[3] = bar(100.9, 101.2, 100.8, 101.0, i=3)
        self.assertEqual(R3.ref_trade(DAY, bars, 2.0)["entry"], 100.9)

    def test_down_bar_shorts_the_low_and_h2_skips_it(self):
        bars = flat_day(bar(100.0, 100.1, 99.4, 99.5), level=99.7)
        bars[3] = bar(99.7, 99.7, 99.0, 99.1, i=3)
        t = R3.ref_trade(DAY, bars, 2.0)
        self.assertEqual((t["side"], t["entry"], round(t["risk"], 6)), (-1, 99.4, 0.2))
        self.assertIsNone(R3.ref_trade(DAY, bars, 2.0, sides=(1,)))

    def test_no_break_no_trade(self):
        self.assertIsNone(R3.ref_trade(DAY, flat_day(bar(100.0, 100.6, 99.9, 100.5)), 2.0))


class Filters(unittest.TestCase):
    def test_eligibility_follows_the_study(self):
        ok = {"open": 20, "rv": 1.5, "atr": 1.0, "vol": 2e6}
        self.assertTrue(R3.eligible(ok))
        for k, v in (("open", 5), ("rv", 0.9), ("atr", 0.4), ("vol", 9e5)):
            self.assertFalse(R3.eligible(dict(ok, **{k: v})), k)
        self.assertFalse(R3.eligible(None))

    def test_day_stats_needs_14_sessions_and_blinds_jumps(self):
        def d(i, o=100.0):
            return (datetime.date(2026, 1, 1) + datetime.timedelta(days=i), 0, [bar(o, o + 1, o - 1, o, v=100)] * 78)
        days = [d(i) for i in range(16)]
        st = R3.day_stats(days)
        self.assertNotIn(days[13][0].isoformat(), st)
        self.assertEqual(round(st[days[14][0].isoformat()]["rv"], 3), 1.0)
        self.assertAlmostEqual(st[days[14][0].isoformat()]["atr"], 2.0)
        days[8] = d(8, o=200.0)                                       # a 100 % jump inside the window
        self.assertEqual(R3.day_stats(days), {})


class TopTwenty(unittest.TestCase):
    def test_ranking_counts_every_eligible_symbol_not_only_those_that_traded(self):
        elig = {"2020-01-02": [["AAA", 9.0], ["BBB", 5.0], ["CCC", 2.0]]}
        keep = R3.top_set(elig, top=2)
        self.assertEqual(keep, {("2020-01-02", "AAA"), ("2020-01-02", "BBB")})
        doc = {"trades": {"H1": [dict(date="2020-01-02", sym="CCC", side=1, entry=10, exit=11, risk=1, outcome="close", rv=2.0)]}}
        self.assertEqual(R3.select(doc, "H1", keep), [])              # CCC traded but was not in the top 2


class Verdict(unittest.TestCase):
    def rows(self, n, exit):
        return [dict(date="%d-%02d-%02d" % (2016 + i // 120, i // 10 % 12 + 1, i % 10 + 1), sym="X", side=1, entry=100.0, exit=exit,
                     risk=1.0, shares=1, outcome="close", rv=2.0) for i in range(n)]

    def test_short_as_long_and_commission(self):
        t = R3.as_long(dict(date="2020-01-02", sym="X", side=-1, entry=100.0, exit=99.0, risk=0.5, outcome="close"))
        self.assertEqual(t["exit"], 101.0)
        self.assertAlmostEqual(B.net(t, R3.COMMISSION)[0], (1.0 - 0.007) / 0.5)

    def test_too_few_and_clear_cases(self):
        self.assertEqual(R3.judge(self.rows(200, 102.0))[0], "no concluyente")
        self.assertEqual(R3.judge(self.rows(1300, 102.0))[0], "CUMPLE")
        self.assertEqual(R3.judge(self.rows(1300, 99.0))[0], "no cumple")


if __name__ == "__main__":
    unittest.main()
