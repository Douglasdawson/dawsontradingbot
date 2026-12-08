"""broker.py against a local fake of Alpaca's REST API, and the runner's use of it. No network."""
import datetime
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tests"))

import broker as B                      # noqa: E402
import runner as R                      # noqa: E402
from _load import FIX                   # noqa: E402

CFG = os.path.join(HERE, "config.json")
SLOW = os.path.join(FIX, "trader-timemachine", "TSLA-60d5m.json.gz")


class Fake(BaseHTTPRequestHandler):
    """state lives on the class; tests reset it. routes: (method, path) -> (code, json)."""
    log, routes = [], {}

    def _do(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n)) if n else None
        Fake.log.append((self.command, self.path, body))
        code, data = Fake.routes.get((self.command, self.path.split("?")[0]), (404, {"message": "no route"}))
        if callable(code):
            code, data = code(body)
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    do_GET = do_POST = do_DELETE = _do

    def log_message(self, *a):
        pass


ORDER = {"symbol": "TSLA", "side": "buy", "qty": "8", "type": "market", "time_in_force": "day", "order_class": "bracket",
         "take_profit_limit_price": "375.90", "stop_loss_stop_price": "358.32"}
ACCT = {"account_number": "PA123", "status": "ACTIVE", "equity": "100000", "trading_blocked": False}


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d" % cls.srv.server_port

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        Fake.log, Fake.routes = [], {}
        self.a = B.Alpaca("k", "s", self.base)

    def test_only_a_paper_active_account_passes(self):
        Fake.routes[("GET", "/v2/account")] = (200, ACCT)
        self.assertEqual(self.a.check(), {"ok": True, "equity": 100000.0, "error": "", "fatal": False})
        for bad, why, fatal in ((dict(ACCT, account_number="123456789"), "not a paper", True),
                                (dict(ACCT, status="ONBOARDING"), "status", False), (dict(ACCT, trading_blocked=True), "blocked", False)):
            Fake.routes[("GET", "/v2/account")] = (200, bad)
            c = self.a.check()
            self.assertFalse(c["ok"])
            self.assertIn(why, c["error"])
            self.assertEqual(c["fatal"], fatal)             # only a live account is untouchable; the rest is "try later"
        Fake.routes[("GET", "/v2/account")] = (401, {"message": "forbidden"})
        c = self.a.check()
        self.assertEqual((c["ok"], c["fatal"]), (False, False))
        Fake.routes[("GET", "/v2/account")] = (200, None)   # a null body must not crash the pass
        self.assertEqual((self.a.check()["ok"], self.a.check()["fatal"]), (False, True))

    def test_the_base_url_is_paper_and_the_switch_needs_both_keys(self):
        self.assertEqual(B.BASE, "https://paper-api.alpaca.markets")
        self.assertIsNone(B.from_env({}))
        self.assertIsNone(B.from_env({"FORWARD_EXECUTE": "alpaca-paper", "ALPACA_API_KEY": "k"}))
        self.assertIsNone(B.from_env({"ALPACA_API_KEY": "k", "ALPACA_SECRET_KEY": "s"}))
        self.assertIsNotNone(B.from_env({"FORWARD_EXECUTE": "alpaca-paper", "ALPACA_API_KEY": "k", "ALPACA_SECRET_KEY": "s"}))

    def test_submit_sends_a_bracket_with_a_stable_client_id(self):
        Fake.routes[("POST", "/v2/orders")] = (200, {"id": "o1", "status": "accepted", "qty": "8", "submitted_at": "t"})
        got = self.a.submit(ORDER, "2026-10-19", "TSLA")
        sent = Fake.log[0][2]
        self.assertEqual((got["id"], sent["client_order_id"], sent["order_class"]), ("o1", "fwd-2026-10-19-TSLA", "bracket"))
        self.assertEqual((sent["take_profit"], sent["stop_loss"], sent["qty"]), ({"limit_price": "375.90"}, {"stop_price": "358.32"}, "8"))

    def test_submit_twice_returns_the_existing_order(self):
        Fake.routes[("POST", "/v2/orders")] = (422, {"message": "client_order_id must be unique"})
        Fake.routes[("GET", "/v2/orders:by_client_order_id")] = (200, {"id": "o1", "status": "filled", "qty": "8"})
        self.assertEqual(self.a.submit(ORDER, "2026-10-19", "TSLA")["id"], "o1")

    def test_a_lost_answer_adopts_the_order_that_was_accepted(self):
        Fake.routes[("POST", "/v2/orders")] = (503, {"message": "upstream"})
        Fake.routes[("GET", "/v2/orders:by_client_order_id")] = (200, {"id": "o9", "status": "accepted", "qty": "8"})
        self.assertEqual(self.a.submit(ORDER, "2026-10-19", "TSLA")["id"], "o9")        # the 5xx hid a live order
        dead = B.Alpaca("k", "s", "http://127.0.0.1:1")                                  # nothing listens: pure network failure
        with self.assertRaises(B.BrokerError):
            dead.submit(ORDER, "2026-10-19", "TSLA")

    def test_a_broken_http_answer_is_a_broker_error_not_a_crash(self):
        import http.client
        import unittest.mock as mock
        with mock.patch("urllib.request.urlopen", side_effect=http.client.IncompleteRead(b"")):
            with self.assertRaises(B.BrokerError):
                self.a._req("GET", "/v2/account")

    def test_find_positions_and_sweep(self):
        Fake.routes[("GET", "/v2/orders:by_client_order_id")] = (404, {"message": "order not found"})
        self.assertIsNone(self.a.find("fwd-x"))
        Fake.routes[("GET", "/v2/positions")] = (200, [{"symbol": "TSLA", "qty": "8"}])
        self.assertEqual(self.a.positions(), [{"symbol": "TSLA", "qty": "8"}])
        Fake.routes[("DELETE", "/v2/positions")] = (207, [{"symbol": "TSLA", "status": 200}])
        self.assertEqual(self.a.sweep(), 1)
        self.assertIn("cancel_orders=true", Fake.log[-1][1])

    def test_a_rejected_order_raises(self):
        Fake.routes[("POST", "/v2/orders")] = (403, {"message": "insufficient buying power"})
        with self.assertRaises(B.BrokerError):
            self.a.submit(ORDER, "2026-10-19", "TSLA")

    def test_flatten_cancels_then_closes_and_tolerates_no_position(self):
        Fake.routes[("GET", "/v2/orders")] = (200, [{"id": "leg1"}, {"id": "leg2"}])
        Fake.routes[("DELETE", "/v2/orders/leg1")] = (204, None)
        Fake.routes[("DELETE", "/v2/orders/leg2")] = (204, None)
        Fake.routes[("DELETE", "/v2/positions/TSLA")] = (200, {"id": "close"})
        self.assertTrue(self.a.flatten("TSLA"))
        self.assertEqual([m + " " + p.split("?")[0] for m, p, _ in Fake.log],
                         ["GET /v2/orders", "DELETE /v2/orders/leg1", "DELETE /v2/orders/leg2", "DELETE /v2/positions/TSLA"])
        Fake.routes[("DELETE", "/v2/positions/TSLA")] = (404, {"message": "position does not exist"})
        self.assertTrue(self.a.flatten("TSLA"))

    def test_flatten_retries_the_close_while_the_cancelled_leg_still_holds_the_shares(self):
        Fake.routes[("GET", "/v2/orders")] = (200, [{"id": "leg1"}])
        Fake.routes[("DELETE", "/v2/orders/leg1")] = (204, None)
        answers = [(403, {"message": "insufficient qty available for order"})] * 2 + [(200, {"id": "close"})]
        Fake.routes[("DELETE", "/v2/positions/TSLA")] = (lambda body: answers.pop(0), None)
        pauses, sleep = [], B.time.sleep
        B.time.sleep = pauses.append
        try:
            self.assertTrue(self.a.flatten("TSLA"))
            self.assertEqual(([m for m, p, _ in Fake.log].count("DELETE"), pauses), (4, [1, B.FLATTEN_PAUSE, B.FLATTEN_PAUSE]))
            Fake.log[:] = []
            Fake.routes[("DELETE", "/v2/positions/TSLA")] = (403, {"message": "insufficient qty available for order"})
            with self.assertRaises(B.BrokerError):          # it gives up, and the runner tries again on its next pass
                self.a.flatten("TSLA")
            self.assertEqual(sum(p.startswith("/v2/positions") for _, p, _ in Fake.log), B.FLATTEN_TRIES)
            Fake.log[:] = []
            Fake.routes[("DELETE", "/v2/positions/TSLA")] = (500, {"message": "boom"})
            with self.assertRaises(B.BrokerError):          # only "shares held" is worth waiting for
                self.a.flatten("TSLA")
            self.assertEqual(sum(p.startswith("/v2/positions") for _, p, _ in Fake.log), 1)
        finally:
            B.time.sleep = sleep

    def test_reconcile_reads_the_exit_leg(self):
        for leg_type, why, px in (("limit", "target", "375.90"), ("stop", "stop", "358.30")):
            Fake.routes[("GET", "/v2/orders/o1")] = (200, {"status": "filled", "filled_avg_price": "364.30", "filled_qty": "8",
                                                           "legs": [{"type": leg_type, "status": "filled", "filled_avg_price": px},
                                                                    {"type": "stop" if leg_type == "limit" else "limit", "status": "canceled"}]})
            r = self.a.reconcile("o1", "TSLA", "2026-10-19")
            self.assertEqual((r["fill_price"], r["exit_price"], r["exit_reason"]), (364.30, float(px), why))

    def test_reconcile_falls_back_to_the_flatten_order(self):
        Fake.routes[("GET", "/v2/orders/o1")] = (200, {"status": "filled", "filled_avg_price": "364.30", "filled_qty": "8",
                                                       "legs": [{"type": "limit", "status": "canceled"}, {"type": "stop", "status": "canceled"}]})
        Fake.routes[("GET", "/v2/orders")] = (200, [{"side": "sell", "status": "filled", "filled_avg_price": "366.00"}])
        r = self.a.reconcile("o1", "TSLA", "2026-10-19")
        self.assertEqual((r["exit_price"], r["exit_reason"]), (366.0, "close"))


class FakeBroker:
    """Duck-typed stand-in for the runner tests. Knobs: ok/fatal (check), fail_submit (BrokerError or any
    exception), exists (an order the broker holds although our POST's answer was lost), reconcile_failures."""
    def __init__(self, ok=True, fatal=False, fail_submit=None, exists=False, reconcile_failures=0, left=None, equity=100000.0):
        self.ok, self.fatal, self.fail_submit, self.exists, self.equity = ok, fatal, fail_submit, exists, equity
        self.reconcile_failures, self.left, self.calls = reconcile_failures, left or [], []

    def check(self):
        return {"ok": self.ok, "equity": self.equity, "error": "" if self.ok else "not a paper account", "fatal": self.fatal}

    def submit(self, order, day, sym):
        self.calls.append(("submit", sym))
        if self.fail_submit:
            raise self.fail_submit
        self.exists = True
        return {"id": "o1", "client_order_id": "fwd-%s-%s" % (day, sym), "status": "accepted", "qty": order["qty"]}

    def find(self, cid):
        self.calls.append(("find", cid))
        return {"id": "o1", "status": "accepted", "qty": "8"} if self.exists else None

    def flatten(self, sym):
        self.calls.append(("flatten", sym))
        return True

    def positions(self):
        self.calls.append(("positions",))
        return list(self.left)

    def sweep(self):
        self.calls.append(("sweep",))
        n, self.left = len(self.left), []
        return n

    def reconcile(self, order_id, sym, day):
        self.calls.append(("reconcile", sym))
        if self.reconcile_failures:
            self.reconcile_failures -= 1
            raise B.BrokerError("503")
        return {"status": "filled", "fill_price": 364.30, "fill_qty": 8.0, "exit_price": 375.90, "exit_reason": "target"}


class RunnerWithBroker(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.off = os.path.join(self.tmp, "off")
        os.makedirs(self.off)
        for name in ("TSLA-60d5m.json.gz", "TSLA.json.gz"):
            shutil.copy(SLOW, os.path.join(self.off, name))
        self.syms = os.path.join(self.tmp, "syms.txt")
        with open(self.syms, "w") as fh:
            fh.write("TSLA\n")
        self.home = os.path.join(self.tmp, "home")

    def tick(self, now, broker):
        return R.tick(datetime.datetime.strptime(now, "%Y-%m-%d %H:%M"), R.read_symbols(self.syms), CFG, self.home,
                      self.off, log=lambda *_: None, broker=broker)[("2026-10-19", "TSLA")]

    def test_without_a_broker_nothing_is_sent(self):
        self.assertNotIn("broker", self.tick("2026-10-19 10:16", None))

    def test_a_passed_order_is_mirrored_once_flattened_at_flat_by_and_reconciled(self):
        b = FakeBroker()
        row = self.tick("2026-10-19 10:16", b)
        self.assertEqual((row["status"], row["broker"]["id"]), ("open", "o1"))
        self.tick("2026-10-19 10:30", b)                                   # a second pass must not resubmit
        self.assertEqual(b.calls, [("positions",), ("submit", "TSLA")])      # positions: the exposure check reads what is held
        row = self.tick("2026-10-19 15:55", b)
        self.assertIn("flattened_at", row["broker"])
        self.tick("2026-10-19 15:56", b)                                   # and not flatten twice
        self.assertEqual(b.calls.count(("flatten", "TSLA")), 1)
        # the fixture holds only part of 19 Oct, so the simulated settle falls back to no_data on the next
        # session; the broker side is reconciled from the real fills all the same
        row = R.tick(datetime.datetime(2026, 10, 20, 10, 0), R.read_symbols(self.syms), CFG, self.home, self.off,
                     log=lambda *_: None, broker=b)[("2026-10-19", "TSLA")]
        self.assertEqual(row["status"], "settled")
        self.assertEqual((row["broker"]["fill_price"], row["broker"]["exit_reason"], row["broker"]["R"]), (364.30, "target", 1.94))
        self.assertEqual(row["broker"]["slippage"], 0.12)                  # real fill 364.30 vs the simulated 364.18
        self.assertEqual(row["broker"]["pnl"], 92.8)

    def test_a_broker_failure_keeps_the_simulated_trade(self):
        row = self.tick("2026-10-19 10:16", FakeBroker(fail_submit=B.BrokerError("insufficient buying power")))
        self.assertEqual(row["status"], "open")
        self.assertIn("insufficient", row["broker"]["error"])
        self.assertNotIn("id", row["broker"])
        self.assertEqual(row["broker"]["cid"], "fwd-2026-10-19-TSLA")

    def test_a_non_paper_account_disables_the_broker(self):
        b = FakeBroker(ok=False, fatal=True)
        self.assertNotIn("broker", self.tick("2026-10-19 10:16", b))
        self.assertEqual(b.calls, [])
        with open(os.path.join(self.home, "watch.json")) as fh:
            w = json.load(fh)
        self.assertFalse(w["broker"]["ok"])

    def after(self, now, b):
        return R.tick(datetime.datetime.strptime(now, "%Y-%m-%d %H:%M"), R.read_symbols(self.syms), CFG, self.home,
                      self.off, log=lambda *_: None, broker=b)

    def watch(self):
        with open(os.path.join(self.home, "watch.json")) as fh:
            return json.load(fh)

    def test_a_lost_post_answer_is_adopted_on_the_next_pass_and_flattened_by_symbol(self):
        b = FakeBroker(fail_submit=B.BrokerError("network: timed out"))
        row = self.tick("2026-10-19 10:16", b)
        self.assertEqual((row["status"], row["broker"]["attempts"]), ("open", 1))
        self.assertNotIn("id", row["broker"])
        b.fail_submit, b.exists = None, True                       # the order had been accepted after all
        row = self.tick("2026-10-19 10:18", b)                     # still fresh: retried, idempotent by client id
        self.assertEqual(row["broker"]["id"], "o1")
        b2 = FakeBroker(fail_submit=B.BrokerError("network: timed out"))
        self.tearDownHome()
        self.tick("2026-10-19 10:16", b2)
        self.tick("2026-10-19 15:55", b2)                          # never got an id, still flattened by symbol
        self.assertIn(("flatten", "TSLA"), b2.calls)

    def tearDownHome(self):
        shutil.rmtree(self.home, True)

    def test_a_stale_trigger_is_journaled_but_never_sent(self):
        b = FakeBroker()
        row = self.tick("2026-10-19 11:40", b)                     # the 10:15 breakout, found 85 minutes late
        self.assertEqual(row["status"], "open")
        self.assertIn("late trigger", row["broker"]["skipped"])
        self.assertNotIn(("submit", "TSLA"), b.calls)
        self.tick("2026-10-19 15:56", b)
        self.assertNotIn(("flatten", "TSLA"), b.calls)             # nothing was ever sent, nothing to flatten

    def test_the_row_is_on_disk_before_the_order_goes_out(self):
        seen = {}

        class Peek(FakeBroker):
            def submit(inner, order, day, sym):
                seen.update({k: v for k, v in R.read_journal(self.home).items()})
                return super().submit(order, day, sym)
        self.tick("2026-10-19 10:16", Peek())
        row = seen[("2026-10-19", "TSLA")]
        self.assertEqual(row["broker"], {"cid": "fwd-2026-10-19-TSLA", "attempts": 0})

    def test_the_capital_is_the_accounts_equity_and_every_limit_a_percentage_of_it(self):
        row = self.tick("2026-10-19 10:16", FakeBroker(equity=100000.0))
        self.assertEqual((row["shares"], row["capital"]), (8, 100000.0))          # the old 50 USD loss cap
        self.home = os.path.join(self.tmp, "home2")
        row = self.tick("2026-10-19 10:16", FakeBroker(equity=200000.0))
        self.assertEqual((row["shares"], row["capital"]), (16, 200000.0))         # the cap doubled with the capital: 100 USD
        eff = R._json(os.path.join(self.home, "config.effective.json"))
        self.assertEqual((eff["budget"], eff["max_loss_per_trade_usd"], eff["max_daily_loss_usd"], eff["max_order_usd"],
                          eff["max_exposure_usd"], eff["max_position_pct"]), (200000.0, 100.0, 500.0, 8000.0, 20000.0, 3.75))

    def test_without_equity_there_are_no_new_entries_instead_of_sizing_with_the_files_5000(self):
        b = FakeBroker(equity=None)
        self.assertIsNone(R.tick(datetime.datetime(2026, 10, 19, 10, 16), ["TSLA"], CFG, self.home, self.off,
                                 log=lambda *_: None, broker=b).get(("2026-10-19", "TSLA")))
        b.equity = 100000.0
        self.assertEqual(self.tick("2026-10-19 10:17", b)["status"], "open")      # back: it trades on the next pass

    def test_a_transient_check_failure_blocks_new_orders_but_not_the_flatten(self):
        b = FakeBroker()
        self.tick("2026-10-19 10:16", b)
        b.ok = False                                               # API down at flat-by
        row = self.tick("2026-10-19 15:55", b)
        self.assertIn("flattened_at", row["broker"])
        self.assertFalse(self.watch()["broker"]["ok"])
        self.assertTrue(any("no está lista" in a for a in self.watch()["alerts"]))

    def test_no_new_order_while_the_broker_is_not_ready_then_it_is_retried(self):
        b = FakeBroker(ok=False)
        row = self.tick("2026-10-19 10:16", b)
        self.assertIn("not ready", row["broker"]["error"])
        self.assertNotIn(("submit", "TSLA"), b.calls)
        b.ok = True
        row = self.tick("2026-10-19 10:19", b)
        self.assertEqual(row["broker"]["id"], "o1")

    def test_the_account_is_swept_before_the_bell_and_the_leftover_is_reported(self):
        b = FakeBroker(left=[{"symbol": "NVDA", "qty": "3"}])
        self.tick("2026-10-19 15:50", b)
        self.assertNotIn(("sweep",), b.calls)
        self.tick("2026-10-19 15:58", b)
        self.assertIn(("sweep",), b.calls)
        self.assertEqual(self.watch()["broker"]["leftover"]["positions"], [{"symbol": "NVDA", "qty": "3"}])
        self.assertTrue(any("posiciones abiertas" in a for a in self.watch()["alerts"]))

    def test_a_reconcile_that_fails_is_retried_until_it_reads_the_exit(self):
        b = FakeBroker(reconcile_failures=2)
        self.tick("2026-10-19 10:16", b)
        self.tick("2026-10-19 15:55", b)
        row = R.tick(datetime.datetime(2026, 10, 20, 10, 0), R.read_symbols(self.syms), CFG, self.home, self.off,
                     log=lambda *_: None, broker=b)[("2026-10-19", "TSLA")]
        self.assertEqual((row["status"], row["broker"]["reconcile_pending"]), ("settled", True))
        row = R.tick(datetime.datetime(2026, 10, 20, 10, 1), R.read_symbols(self.syms), CFG, self.home, self.off,
                     log=lambda *_: None, broker=b)[("2026-10-19", "TSLA")]
        self.assertTrue(row["broker"]["reconcile_pending"])
        row = R.tick(datetime.datetime(2026, 10, 20, 10, 2), R.read_symbols(self.syms), CFG, self.home, self.off,
                     log=lambda *_: None, broker=b)[("2026-10-19", "TSLA")]
        self.assertFalse(row["broker"]["reconcile_pending"])
        self.assertEqual((row["broker"]["exit_reason"], row["broker"]["R"]), ("target", 1.94))

    def test_an_unexpected_error_in_one_symbol_does_not_stop_the_pass(self):
        orig = R.chain
        R.chain = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
        self.addCleanup(setattr, R, "chain", orig)
        rows = self.after("2026-10-19 10:16", None)
        self.assertEqual(rows, {})
        self.assertEqual(self.watch()["symbols"]["TSLA"]["status"], "error")

    def test_every_row_says_which_code_and_config_made_it(self):
        row = self.tick("2026-10-19 10:16", None)
        self.assertEqual(sorted(row["run"]), ["cfg", "code", "symbols"])
        self.assertEqual(len(row["run"]["code"]), 12)

    def test_the_day_limits_hold_across_symbols(self):
        cfg = os.path.join(self.tmp, "cfg.json")
        with open(CFG) as fh:
            c = json.load(fh)
        c["max_trades_per_day"] = 0
        with open(cfg, "w") as fh:
            json.dump(c, fh)
        row = R.tick(datetime.datetime(2026, 10, 19, 10, 16), ["TSLA"], cfg, self.home, self.off, log=lambda *_: None)[("2026-10-19", "TSLA")]
        self.assertEqual(row["status"], "blocked")
        self.assertIn("daily limit", row["reason"])

    def test_a_bad_journal_line_is_set_aside_not_fatal(self):
        os.makedirs(self.home)
        with open(os.path.join(self.home, "journal.jsonl"), "w") as fh:
            fh.write('{"date": "2026-10-16", "symbol": "TSLA", "status": "no_trade"}\nnot json\n')
        rows = R.read_journal(self.home)
        self.assertEqual(list(rows), [("2026-10-16", "TSLA")])
        with open(os.path.join(self.home, "journal.corrupt")) as fh:
            self.assertEqual(fh.read(), "not json\n")

    def test_the_watch_file_lists_every_symbol_also_one_with_a_trade(self):
        self.tick("2026-10-19 10:16", None)
        self.assertEqual(self.watch()["symbols"]["TSLA"]["status"], "open")


if __name__ == "__main__":
    unittest.main()
