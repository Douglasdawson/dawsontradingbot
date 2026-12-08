import datetime
import gzip
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tests"))

import runner as R                      # noqa: E402
from _load import FIX, load             # noqa: E402

TM = load("trader-timemachine", "timemachine")
CFG = os.path.join(HERE, "config.json")
SLOW = os.path.join(FIX, "trader-timemachine", "TSLA-60d5m.json.gz")


def sessions():
    with gzip.open(SLOW, "rt", encoding="utf-8") as fh:
        text = fh.read()
    _, bars, _ = TM.parse_bars(TM.chart_result(text, "TSLA"), datetime.datetime(2099, 1, 1))
    full, _ = TM.full_sessions(TM.split_sessions(bars), "2026-10-19")
    return full


class Cadence(unittest.TestCase):
    def test_pause_counts_from_the_start_of_the_pass(self):
        slept = []
        self.assertEqual(R.pause(100.0, now=lambda: 105.0, sleep=slept.append), 55.0)   # a 5 s pass sleeps 55 s
        self.assertEqual(slept, [55.0])
        slept.clear()
        self.assertEqual(R.pause(100.0, now=lambda: 175.0, sleep=slept.append), 0.0)    # a pass over 60 s does not sleep
        self.assertEqual(slept, [])


class Why(unittest.TestCase):
    def test_a_json_refusal_is_read_whole_not_by_its_last_line(self):
        out = '{\n  "sizing": {\n    "refusal": "one share risks $58.57"\n  },\n  "orders": []\n}\n'
        self.assertEqual(R._why(out), "one share risks $58.57")       # the last line used to be "}"
        self.assertEqual(R._why("boom\nit failed\n"), "it failed")
        self.assertEqual(R._why(""), "no output")


class Exposure(unittest.TestCase):
    DAY = datetime.date(2026, 12, 7)

    def rows(self):
        return {("2026-12-07", "AMD"): {"status": "open", "entry": 400.0, "shares": 8},
                ("2026-12-07", "XOM"): {"status": "open", "entry": 160.0, "shares": 20},
                ("2026-12-04", "COST"): {"status": "settled", "entry": 900.0, "shares": 3}}

    def test_held_uses_the_broker_positions_when_it_answers(self):
        self.assertEqual(R.held_usd(self.rows(), self.DAY, [{"symbol": "AMD", "qty": "8"}]), 3200.0)   # XOM already out

    def test_held_counts_an_order_sent_in_this_pass_that_is_not_a_position_yet(self):
        self.assertEqual(R.held_usd(self.rows(), self.DAY, [], sent={"XOM"}), 3200.0)

    def test_held_without_a_broker_counts_every_open_row_of_today(self):
        self.assertEqual(R.held_usd(self.rows(), self.DAY, None), 6400.0)

    def test_the_cap_blocks_the_order_that_passes_it_and_lets_the_one_that_fits(self):
        new = {"shares": 10, "entry": 400.0, "max_loss": 40}
        cfg = R.effective_config(CFG, tempfile.mkdtemp(), 100000.0)                  # 10 % of the capital = 10 000 USD
        why = R.daily_block({}, self.DAY, new, cfg, held=6500.0)
        self.assertTrue(why.startswith("exposure:"), why)
        self.assertEqual(R.daily_block({}, self.DAY, new, cfg, held=6000.0), "")      # 10 000 exactly fits
        self.assertEqual(R.daily_block({}, self.DAY, new, CFG, held=99999.0), "")     # no capital known, no exposure rule


class Forward(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.off = os.path.join(self.tmp, "off")
        os.makedirs(self.off)
        for name in ("TSLA-60d5m.json.gz", "TSLA.json.gz"):      # entry and time machine name it differently
            shutil.copy(SLOW, os.path.join(self.off, name))
        self.syms = os.path.join(self.tmp, "syms.txt")
        with open(self.syms, "w") as fh:
            fh.write("TSLA\n")
        self.home = os.path.join(self.tmp, "home")

    def tick(self, now):
        return R.tick(datetime.datetime.strptime(now, "%Y-%m-%d %H:%M"), R.read_symbols(self.syms), CFG,
                      self.home, self.off, log=lambda *_: None)

    def test_trigger_writes_the_plan_and_the_prediction(self):
        row = self.tick("2026-10-19 10:16")[("2026-10-19", "TSLA")]
        self.assertEqual((row["status"], row["verdict"]), ("open", "PASS"))
        self.assertEqual((row["entry"], row["stop"], row["target"], row["shares"]), (364.18, 358.32, 375.9, 8))
        self.assertAlmostEqual(row["tm"]["p_target"] + row["tm"]["p_stop"] + row["tm"]["p_neither"], 1, places=2)
        self.assertEqual(row["until"], "15:55")

    def test_the_bars_of_the_decision_are_kept(self):
        self.tick("2026-10-19 10:16")
        bars = R._json(os.path.join(self.home, "days", "2026-10-19", "TSLA", "bars.json"))
        self.assertTrue(bars["bars"] and bars["fetched_at"])

    def config(self, **over):
        cfg = R._json(CFG)
        cfg.update(over)
        path = os.path.join(self.tmp, "cfg.json")
        with open(path, "w") as fh:
            json.dump(cfg, fh)
        return path

    def tick_with(self, cfg, now):
        return R.tick(datetime.datetime.strptime(now, "%Y-%m-%d %H:%M"), R.read_symbols(self.syms), cfg,
                      self.home, self.off, log=lambda *_: None)

    def test_the_loss_cap_leaves_room_for_the_slippage(self):
        # 8 shares x 5.86 = 46.88 fits a 48 cap on the planned price, but 8 x (5.86 + 0.30) = 49.28 does not: 7 shares
        row = self.tick_with(self.config(max_loss_per_trade_usd=48), "2026-10-19 10:16")[("2026-10-19", "TSLA")]
        self.assertEqual((row["shares"], row["shares_sized"]), (7, 8))
        order = R._json(os.path.join(self.home, "days", "2026-10-19", "TSLA", "orders.json"))["orders"][0]
        self.assertEqual((order["qty"], order["plan"]["max_loss"]), ("7", 41.02))
        self.assertEqual(row["status"], "open")

    def test_a_size_refusal_says_why_instead_of_a_brace(self):
        row = self.tick_with(self.config(max_loss_per_trade_usd=5), "2026-10-19 10:16")[("2026-10-19", "TSLA")]
        self.assertEqual(row["status"], "blocked")
        self.assertNotEqual(row["reason"], "size: }")
        self.assertIn("one share", row["reason"])

    def test_a_second_pass_changes_nothing(self):
        first = self.tick("2026-10-19 10:16")[("2026-10-19", "TSLA")]
        self.assertEqual(self.tick("2026-10-19 10:20")[("2026-10-19", "TSLA")], first)

    def test_no_entry_before_the_range_is_set(self):
        self.assertEqual(self.tick("2026-10-19 09:40"), {})

    def test_closed_market_does_nothing(self):
        self.assertEqual(self.tick("2026-10-18 11:00"), {})          # a Sunday

    def test_day_without_a_breakout_is_a_no_trade_after_the_cutoff(self):
        rule = {"setup": "orb", "or_minutes": 15, "stop_rule": "or_mid", "target_r": 2.0}
        hit = {t["date"] for t in TM.history_replay(sessions(), rule, 76)["trades"]}
        day = next(d for d, _ in sessions() if d not in hit and datetime.date.fromisoformat(d).weekday() < 5)
        row = self.tick(day + " 15:40")[(day, "TSLA")]
        self.assertEqual(row["status"], "no_trade")

    def test_settle_agrees_with_history_replay_on_every_past_trade(self):
        rule = {"setup": "orb", "or_minutes": 15, "stop_rule": "or_mid", "target_r": 2.0}
        full = sessions()
        trades = TM.history_replay(full, rule, 76)["trades"]
        self.assertGreater(len(trades), 10)
        by_date = dict(full)
        for t in trades:
            mins = datetime.datetime.strptime(t["time"], "%I:%M %p")
            bar = (mins.hour * 60 + mins.minute - 570) // 5 - 1
            row = {"entry": t["entry"], "stop": t["stop"], "target": t["target"], "entry_bar": bar,
                   "last_slot": 76, "shares": 10}
            out = R.settle(row, dict(enumerate(by_date[t["date"]])))
            self.assertEqual((out["outcome"], out["R"]), (t["outcome"], t["R"]), t)

    def test_settle_waits_for_the_last_bar(self):
        row = {"entry": 100.0, "stop": 99.0, "target": 102.0, "entry_bar": 10, "last_slot": 76, "shares": 1}
        bars = {11: {"h": 100.5, "l": 99.5, "c": 100.2}, 12: {"h": 100.6, "l": 99.6, "c": 100.4}}
        self.assertIsNone(R.settle(row, bars))

    def test_early_close_flattens_five_minutes_before_the_bell(self):
        self.assertEqual(R.until_for(datetime.date(2026, 11, 27), "15:55"), ("12:55", 40))
        self.assertEqual(R.until_for(datetime.date(2026, 10, 19), "15:55"), ("15:55", 76))

    def test_tick_drops_no_trade_rows_of_unknown_symbols(self):
        with tempfile.TemporaryDirectory() as root:
            R.write_journal(root, {("2026-10-19", "THE"): {"date": "2026-10-19", "symbol": "THE", "status": "no_trade"},
                                   ("2026-10-19", "TSLA"): {"date": "2026-10-19", "symbol": "TSLA", "status": "no_trade"}})
            R.tick(datetime.datetime(2026, 10, 17, 11, 0), ["TSLA"], os.path.join(R.HERE, "config.json"), root, offline=FIX, log=lambda *a: None)
            self.assertEqual(list(R.read_journal(root)), [("2026-10-19", "TSLA")])

    def test_symbols_file_ignores_comments(self):
        syms = R.read_symbols()
        self.assertEqual(len(syms), 10)                          # the comment line adds no tickers
        self.assertEqual(len(set(syms)), 10)
        self.assertTrue(all(s.isalpha() and s.isupper() and len(s) <= 5 for s in syms), syms)
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
            fh.write("# a comment with words\nTSLA nvda  # trailing note\n")
        self.assertEqual(R.read_symbols(fh.name), ["TSLA", "NVDA"])
        os.unlink(fh.name)


if __name__ == "__main__":
    unittest.main()
