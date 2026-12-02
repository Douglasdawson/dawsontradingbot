"""backtest/run.py: the simulator is the bot's own rule, and its statistics do what the pre-registration says. No network."""
import datetime
import gzip
import json
import os
import random
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import run as B                     # noqa: E402
from _load import FIX               # noqa: E402

E = B.E
DAY = datetime.date(2026, 10, 19)
OPEN_TS = 1792416600                # 2026-10-19 09:30 New York = 13:30 UTC
CFG = json.load(open(B.CFG, encoding="utf-8"))


def fixture_bars():
    with open(os.path.join(FIX, "trader-entry", "TSLA-2026-10-19-5m.json"), encoding="utf-8") as fh:
        bars = [b for b in E.parse_chart(fh.read(), "TSLA")["bars"] if b["t"] % 300 == 0 and OPEN_TS <= b["t"] < OPEN_TS + 78 * 300]
    return bars


def t(date, entry, exit, risk=1.0, shares=10, outcome="close", sym="X", rv=1.5):
    return {"date": date, "sym": sym, "entry": entry, "exit": exit, "risk": risk, "shares": shares, "outcome": outcome, "rv": rv}


class SameRuleAsTheBot(unittest.TestCase):
    def test_the_fixture_day_gives_the_numbers_the_runner_test_checks(self):
        got = B.setup("TSLA", DAY, fixture_bars(), 15, "09:45", 2, CFG)
        self.assertEqual((got["entry"], got["stop"], got["target"], got["shares"]), (364.18, 358.32, 375.9, 8))

    def test_plan_rounds_like_trader_exit_and_refuses_the_same_things(self):
        stop, target = B.plan(366.0, 360.0, 364.18, 2)
        self.assertEqual((float(stop), float(target)), (363.0, 366.54))
        self.assertIsNotNone(B.plan(100.0, 99.99, 100.5, 2))        # stop at 99.99, risk 0.51: fine ...
        self.assertIsNone(B.plan(100.0, 100.0, 100.5, 2))           # ... a flat range is refused
        self.assertIsNone(B.plan(100.06, 99.94, 100.02, 2))         # stop 100.00 under entry 100.02: under 0.05 %
        self.assertEqual(float(B.plan(110.0, 100.0, 108.0, None)[1]) > 1000, True)

    def test_size_takes_the_tightest_limit(self):
        self.assertEqual(B.size(CFG, 5.86, 364.18), 8)               # 50 / 5.86
        self.assertEqual(B.size(CFG, 0.10, 100.0), 37)               # position cap 3750 / 100 beats 50 / 0.10

    def test_net_pays_the_slip_on_both_sides(self):
        r, usd = B.net(t("2020-01-02", 100.0, 102.0, risk=1.0, shares=10), 0.02)
        self.assertEqual((round(r, 2), round(usd, 2)), (1.96, 19.6))


class WholeSession(unittest.TestCase):
    def day(self, edits):
        bars = [{"t": OPEN_TS + i * 300, "o": 100.3, "h": 100.5, "l": 100.2, "c": 100.3, "v": 1000} for i in range(78)]
        for i, e in edits.items():
            bars[i].update(e)
        return bars

    def test_breakout_then_target_pays_two_r(self):
        bars = self.day({0: {"h": 101.0, "l": 99.0}, 3: {"c": 101.5, "h": 101.6}, 4: {"h": 105.0}})
        got = B.trade("X", DAY, bars, OPEN_TS, 15, "09:45", 2, CFG)
        self.assertEqual((got["entry"], got["stop"], got["shares"], got["outcome"], got["exit"]), (101.5, 100.0, 33, "target", 104.5))
        self.assertEqual(B.net(got, 0.0)[0], 2.0)

    def test_stop_is_checked_before_target_inside_one_bar(self):
        bars = self.day({0: {"h": 101.0, "l": 99.0}, 3: {"c": 101.5, "h": 101.6}, 4: {"h": 105.0, "l": 99.0}})
        self.assertEqual(B.trade("X", DAY, bars, OPEN_TS, 15, "09:45", 2, CFG)["outcome"], "stop")

    def test_no_target_holds_to_the_flat_by_close(self):
        bars = self.day({0: {"h": 101.0, "l": 99.0}, 3: {"c": 101.5, "h": 101.6}, 4: {"h": 105.0}, 76: {"c": 103.0}})
        got = B.trade("X", DAY, bars, OPEN_TS, 15, "09:45", None, CFG)
        self.assertEqual((got["outcome"], got["exit"]), ("close", 103.0))

    def test_five_minute_range_enters_from_0935(self):
        bars = self.day({0: {"h": 101.0, "l": 99.0, "c": 100.0}, 1: {"c": 101.5, "h": 101.6}})
        self.assertEqual(B.trade("X", DAY, bars, OPEN_TS, 5, "09:35", 2, CFG)["slot"], 1)
        self.assertIsNone(B.trade("X", DAY, bars, OPEN_TS, 5, "09:45", 2, CFG))


class RelativeVolume(unittest.TestCase):
    def days(self, vols, opens=None):
        out = []
        for i, v in enumerate(vols):
            o = (opens or {}).get(i, 100.0)
            bars = [{"t": 0, "o": o, "h": o, "l": o, "c": 100.0, "v": v}]
            out.append((datetime.date(2020, 1, 1) + datetime.timedelta(days=i), 0, bars))
        return out

    def test_needs_fourteen_sessions_and_divides_by_their_mean(self):
        rv = B.rel_volumes(self.days([100] * 14 + [250]))
        self.assertEqual(list(rv), ["2020-01-15"])
        self.assertEqual(rv["2020-01-15"], 2.5)

    def test_a_split_sized_jump_blinds_the_next_fourteen_sessions(self):
        rv = B.rel_volumes(self.days([100] * 40, opens={20: 25.0}))
        self.assertIn("2020-01-20", rv)                              # before the jump
        self.assertNotIn("2020-01-21", rv)                           # the jump day itself
        self.assertNotIn("2020-02-03", rv)                           # day 34, still inside the 14 after
        self.assertIn("2020-02-05", rv)                              # 15 sessions later it is back


class Control(unittest.TestCase):
    def test_a_shuffled_day_keeps_its_volume_and_stays_valid(self):
        bars = fixture_bars()
        mix = B.shuffled(bars, random.Random(1))
        self.assertEqual([b["v"] for b in mix], [b["v"] for b in bars])
        self.assertTrue(all(b["h"] >= max(b["o"], b["c"]) - 1e-9 and b["l"] <= min(b["o"], b["c"]) + 1e-9 for b in mix))
        self.assertEqual(len(mix), len(bars))
        self.assertNotEqual([b["c"] for b in mix], [b["c"] for b in bars])


class Statistics(unittest.TestCase):
    ROWS = [t("2020-01-02", 100, 102, outcome="target"), t("2020-01-03", 100, 99, outcome="stop"),
            t("2021-01-04", 100, 102, outcome="target", sym="Y"), t("2021-01-04", 100, 99, outcome="stop")]

    def test_stats_counts_hits_dollars_and_years(self):
        s = B.stats(self.ROWS, slip=0.0)
        self.assertEqual((s["n"], s["hit"], s["mean_R"], s["usd"]), (4, 50.0, 0.5, 5.0))
        self.assertEqual(s["by_year"], {"2020": [2, 0.5], "2021": [2, 0.5]})
        self.assertEqual((s["pf"], s["total"]), (2.0, 20.0))

    def test_bootstrap_is_repeatable_and_brackets_the_mean(self):
        a, b = B.bootstrap(self.ROWS, 0.0, n=500), B.bootstrap(self.ROWS, 0.0, n=500)
        self.assertEqual(a, b)
        self.assertLessEqual(a[0], 0.5)
        self.assertGreaterEqual(a[1], 0.5)

    def test_pick_keeps_the_top_n_by_relative_volume_each_day(self):
        rows = [t("2020-01-02", 1, 1, sym=s, rv=r) for s, r in (("A", 3.0), ("B", 2.0), ("C", 1.2), ("D", 0.5))]
        got = B.pick(rows, (2016, 2026), rv_min=1, top=2)
        self.assertEqual([r["sym"] for r in got], ["A", "B"])
        self.assertEqual(len(B.pick(rows, (2021, 2026))), 0)

    def test_report_runs_on_a_tiny_book_and_names_no_winner_it_cannot_prove(self):
        trades = {k: [] for k in B.CONFIGS}
        for i in range(30):
            trades["A15_2R"].append(t("2017-03-%02d" % (i % 28 + 1), 100, 99, outcome="stop", sym="TSLA"))
        rep = B.report({"symbols": {"TSLA": 1}, "trades": trades})
        self.assertEqual(rep["any_pass"], [])
        self.assertIsNone(rep["best_in_selection"])                  # under 300 trades in the selection years
        self.assertEqual(rep["n_variants"], 7)


if __name__ == "__main__":
    unittest.main()
