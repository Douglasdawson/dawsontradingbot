"""notify.py: what is sent, when, and never twice. A recording stand-in replaces Telegram."""
import datetime
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import notify as N  # noqa: E402

OPEN, CLOSE = datetime.time(9, 30), datetime.time(16, 0)
SESS = (OPEN, CLOSE)


def row(sym, R=1.94, pnl=92.8, real=True, pending=False):
    b = {"cid": "c", "id": "o1", "fill_price": 364.3, "R": R, "pnl": pnl, "slippage": 0.12, "exit_reason": "target",
         "reconcile_pending": pending} if real else {}
    return {"date": "2026-12-02", "symbol": sym, "status": "settled", "R": 2.0, "pnl": 100.0, "outcome": "target",
            "tm": {"p_target": 0.35}, "broker": b}


class Notify(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.sent = []

    def send(self, text, log=print):
        self.sent.append(text)
        return True

    def go(self, rows, alerts, et, utc=None):
        et = datetime.datetime.strptime(et, "%Y-%m-%d %H:%M")
        utc = utc or et + datetime.timedelta(hours=5)
        N.after_tick(rows, alerts, et, utc, SESS, self.root, send=self.send)

    def test_without_credentials_nothing_is_sent(self):
        os.environ.pop("TELEGRAM_BOT_TOKEN", None)
        self.assertFalse(N.send("x"))

    def test_the_first_run_does_not_replay_history(self):
        rows = {("2026-12-01", "TSLA"): dict(row("TSLA"), date="2026-12-01")}
        self.go(rows, [], "2026-12-02 12:00", datetime.datetime(2026, 12, 2, 12, 0))
        self.assertEqual(self.sent, [])

    def test_an_alert_is_sent_once_per_day_and_only_the_new_ones(self):
        self.go({}, [], "2026-12-02 08:00")
        self.go({}, ["a"], "2026-12-02 10:00")
        self.go({}, ["a"], "2026-12-02 10:01")
        self.go({}, ["a", "b"], "2026-12-02 10:02")
        self.assertEqual(len(self.sent), 2)
        self.assertIn("• b", self.sent[1])
        self.assertNotIn("• a", self.sent[1])

    def test_the_close_summary_waits_for_the_real_fills_then_goes_once(self):
        self.go({}, [], "2026-12-02 08:00")                                  # seeds the state
        rows = {("2026-12-02", "TSLA"): row("TSLA", pending=True)}
        self.go(rows, [], "2026-12-02 16:10")
        self.assertEqual(self.sent, [])                                      # reconcile still pending
        rows = {("2026-12-02", "TSLA"): row("TSLA"), ("2026-12-02", "NVDA"): row("NVDA", R=-1.0, pnl=-48.0)}
        self.go(rows, [], "2026-12-02 16:20")
        self.go(rows, [], "2026-12-02 16:21")
        self.assertEqual(len(self.sent), 1)
        t = self.sent[0]
        self.assertIn("2 operaciones", t)
        self.assertIn("simulación +200 $ · Alpaca +45 $", t)
        self.assertIn("ganó", t)
        self.assertIn("perdió", t)

    def test_the_close_summary_goes_anyway_after_the_grace_period(self):
        self.go({}, [], "2026-12-02 08:00")
        rows = {("2026-12-02", "TSLA"): row("TSLA", pending=True)}
        self.go(rows, [], "2026-12-02 17:31")
        self.assertEqual(len(self.sent), 1)

    def test_a_quiet_day_still_gets_its_one_line(self):
        self.go({}, [], "2026-12-02 08:00")
        self.go({}, [], "2026-12-02 16:06")
        self.assertIn("no hizo ninguna operación", self.sent[0])

    def test_the_detail_goes_next_morning_once_with_the_cumulative(self):
        self.go({}, [], "2026-12-02 08:00")
        rows = {("2026-12-02", "TSLA"): row("TSLA"), ("2026-12-02", "NVDA"): row("NVDA", R=1.5, pnl=70.0)}
        self.go(rows, [], "2026-12-03 00:30", datetime.datetime(2026, 12, 3, 5, 30))      # before 05:55 UTC
        self.assertEqual(self.sent, [])
        self.go(rows, [], "2026-12-03 01:00", datetime.datetime(2026, 12, 3, 6, 0))
        self.go(rows, [], "2026-12-03 01:01", datetime.datetime(2026, 12, 3, 6, 1))
        self.assertEqual(len(self.sent), 1)
        t = self.sent[0]
        self.assertIn("Detalle de la sesión · mié 2 dic", t)
        self.assertIn("35 % de opciones de llegar al objetivo", t)
        self.assertIn("diferencia media de 19 $", t)    # (|100-92.8| + |100-70|) / 2 = 18.6 -> 19; limit 0.15*50 = 7.5 -> 8
        self.assertNotIn("R)", t)
        self.assertIn("real acumulada en Alpaca: +163 $", t)

    def test_texts_are_html_safe_and_in_spanish(self):
        rows = {("2026-12-02", "A<B"): dict(row("A<B"), broker={"cid": "c", "skipped": "late trigger: found 80 min after"})}
        t = N.close_text(rows, "2026-12-02", {})
        self.assertIn("A&lt;B", t)
        self.assertIn("se detectó tarde", t)
        self.assertNotIn("<B", t)

    def test_coverage_counts_passes_inside_the_session_only(self):
        for hhmm in ("09:29", "09:30", "09:31", "16:04", "16:05"):
            N.count_tick(self.root, datetime.datetime.strptime("2026-12-02 " + hhmm, "%Y-%m-%d %H:%M"), SESS)
        cov = N._load(self.root, "coverage.json")
        self.assertEqual((cov["2026-12-02"], cov["_expected_2026-12-02"]), (3, 395))


if __name__ == "__main__":
    unittest.main()
