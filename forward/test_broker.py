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
        self.assertEqual(self.a.check(), {"ok": True, "equity": 100000.0, "error": ""})
        for bad, why in ((dict(ACCT, account_number="123456789"), "not a paper"), (dict(ACCT, status="ONBOARDING"), "status"),
                         (dict(ACCT, trading_blocked=True), "blocked")):
            Fake.routes[("GET", "/v2/account")] = (200, bad)
            c = self.a.check()
            self.assertFalse(c["ok"])
            self.assertIn(why, c["error"])
        Fake.routes[("GET", "/v2/account")] = (401, {"message": "forbidden"})
        self.assertFalse(self.a.check()["ok"])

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
        Fake.routes[("DELETE", "/v2/positions/TSLA")] = (403, {"message": "qty held for orders"})
        with self.assertRaises(B.BrokerError):
            self.a.flatten("TSLA")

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
    """Duck-typed stand-in for the runner tests."""
    def __init__(self, ok=True, fail_submit=False):
        self.ok, self.fail_submit, self.calls = ok, fail_submit, []

    def check(self):
        return {"ok": self.ok, "equity": 100000.0, "error": "" if self.ok else "not a paper account"}

    def submit(self, order, day, sym):
        self.calls.append(("submit", sym))
        if self.fail_submit:
            raise B.BrokerError("insufficient buying power")
        return {"id": "o1", "status": "accepted", "qty": order["qty"]}

    def flatten(self, sym):
        self.calls.append(("flatten", sym))
        return True

    def reconcile(self, order_id, sym, day):
        self.calls.append(("reconcile", sym))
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
        self.assertEqual(b.calls, [("submit", "TSLA")])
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
        row = self.tick("2026-10-19 10:16", FakeBroker(fail_submit=True))
        self.assertEqual(row["status"], "open")
        self.assertIn("insufficient", row["broker"]["error"])
        self.assertNotIn("id", row["broker"])

    def test_a_non_paper_account_disables_the_broker(self):
        b = FakeBroker(ok=False)
        self.assertNotIn("broker", self.tick("2026-10-19 10:16", b))
        self.assertEqual(b.calls, [])
        with open(os.path.join(self.home, "watch.json")) as fh:
            w = json.load(fh)
        self.assertFalse(w["broker"]["ok"])


if __name__ == "__main__":
    unittest.main()
