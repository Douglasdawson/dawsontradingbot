"""marketdata.py: Alpaca bars -> Yahoo shape, the comparison, and that it can never touch a decision. No network."""
import datetime
import gzip
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tests"))

import broker as B                      # noqa: E402
import marketdata as MD                 # noqa: E402
import notify as N                      # noqa: E402
import runner as R                      # noqa: E402
from _load import FIX                   # noqa: E402

E = R.E
CFG = os.path.join(HERE, "config.json")
ONE_DAY = os.path.join(FIX, "trader-entry", "TSLA-2026-10-19-5m.json")
SIXTY = os.path.join(FIX, "trader-timemachine", "TSLA-60d5m.json.gz")
DAY = datetime.date(2026, 10, 19)


def text(path):
    with (gzip.open(path, "rt", encoding="utf-8") if path.endswith(".gz") else open(path, encoding="utf-8")) as fh:
        return fh.read()


def grid(path):
    return [b for b in E.parse_chart(text(path), "TSLA")["bars"] if b["t"] % 300 == 0]


def alpaca_json(rows):
    return [{"t": MD._rfc(r["t"]), "o": r["o"], "h": r["h"], "l": r["l"], "c": r["c"], "v": r["v"]} for r in rows]


class StubData:
    """Stands in for the Alpaca data client: serves the 60-day fixture, filtered like the real API would."""
    def __init__(self, shift=0.0, fail=None):
        self.rows, self.shift, self.fail, self.calls = grid(SIXTY), shift, fail, []

    def _ok(self, method, path, body=None, query=None):
        self.calls.append((method, path, query))
        if self.fail:
            raise self.fail
        lo = MD._epoch(query["start"])
        hi = MD._epoch(query["end"]) if "end" in query else 1 << 40
        rows = [dict(r, c=r["c"] + self.shift) for r in self.rows if lo <= r["t"] < hi]
        return {"bars": alpaca_json(rows), "next_page_token": None}


class Conversion(unittest.TestCase):
    def test_the_converted_bars_trigger_exactly_like_the_originals(self):
        rows = grid(ONE_DAY)
        sym_text = MD.to_yahoo("TSLA", rows)
        back = E.parse_chart(sym_text, "TSLA")
        self.assertEqual(back["bars"], rows)
        self.assertEqual((back["symbol"], back["meta"]["dataGranularity"]), ("TSLA", "5m"))
        self.assertEqual(back["data_time"], rows[-1]["t"] + 300)
        now = datetime.datetime(2026, 10, 19, 20, 20)
        cfg = E.read_config(CFG)
        want = E.evaluate(E.parse_chart(text(ONE_DAY), "TSLA"), now, cfg=cfg)
        got = MD.trigger_of(E, "TSLA", rows, now, cfg)
        self.assertEqual((got["status"], got["at"], got["price"]),
                         (want["status"], want["trigger"]["close_time"], want["trigger"]["price"]))

    def test_class_share_symbols_use_yahoo_spelling(self):
        self.assertEqual(json.loads(MD.to_yahoo("BRK.B", []))["chart"]["result"][0]["meta"]["symbol"], "BRK-B")

    def test_diff_counts_cents_on_shared_bars(self):
        a = grid(ONE_DAY)
        b = [dict(x, c=x["c"] + 0.05) for x in a[:-1]]
        d = MD.diff(a, b)
        self.assertEqual((d["common"], d["missing"], d["close_mean"], d["close_max"], d["same_close"]), (len(a) - 1, 1, 5.0, 5, 0))


class Client(unittest.TestCase):
    def test_pages_are_followed_and_the_feed_and_window_are_sent(self):
        seen = []

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                q = parse_qs(urlparse(self.path).query)
                seen.append((urlparse(self.path).path, {k: v[0] for k, v in q.items()}, self.headers.get("APCA-API-KEY-ID")))
                first = "page_token" not in q
                body = {"bars": [{"t": "2026-10-19T13:30:00Z" if first else "2026-10-19T13:35:00Z", "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 9}],
                        "next_page_token": "p2" if first else None}
                raw = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *a):
                pass

        srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        cl = B.Alpaca("KEY", "SEC", base="http://127.0.0.1:%d" % srv.server_port)
        got = MD.bars(cl, "TSLA", 1792416600, 1792440000, "sip")
        self.assertEqual([r["t"] for r in got], [1792416600, 1792416900])
        self.assertEqual(seen[0][0], "/v2/stocks/TSLA/bars")
        self.assertEqual((seen[0][1]["feed"], seen[0][1]["timeframe"], seen[1][1]["page_token"], seen[0][2]), ("sip", "5Min", "p2", "KEY"))

    def test_the_client_only_exists_with_keys_and_never_points_at_the_broker(self):
        self.assertIsNone(MD.client({}))
        self.assertIsNone(MD.client({"ALPACA_API_KEY": "a", "ALPACA_SECRET_KEY": "b", "DATA_SHADOW": "off"}))
        cl = MD.client({"ALPACA_API_KEY": "a", "ALPACA_SECRET_KEY": "b"})
        self.assertEqual(cl.base, MD.DATA)
        self.assertNotEqual(cl.base, B.BASE)


class Shadow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.real = E.yahoo_get
        self.addCleanup(setattr, E, "yahoo_get", self.real)
        MD.SEEN.clear()
        MD._tries.clear()
        E.yahoo_get = lambda path: text(SIXTY) if "range=60d" in path else text(ONE_DAY)

    def test_the_wrapper_always_returns_what_yahoo_sent(self):
        MD.wrap_yahoo(E, lambda: "2026-10-19")
        self.assertEqual(E.yahoo_get(E.chart_path("TSLA", "1d", "5m")), text(ONE_DAY))
        E.yahoo_get = lambda path: "not json"                      # a parse error in the note must not leak
        MD.wrap_yahoo(E, lambda: "2026-10-19")
        self.assertEqual(E.yahoo_get(E.chart_path("TSLA", "1d", "5m")), "not json")

    def test_note_keeps_only_the_first_sighting_and_ignores_old_bars(self):
        rows = [{"t": 1000, "o": 1, "h": 1, "l": 1, "c": 1, "v": 1}, {"t": 1300, "o": 1, "h": 1, "l": 1, "c": 1, "v": 1}]
        MD.note("d", "X", "iex", rows, 1000 + 300 + 20)             # bar 1000 closed 20 s ago, bar 1300 still forming
        MD.note("d", "X", "iex", rows, 1000 + 300 + 80)
        self.assertEqual(MD.lag_summary("d"), {"iex": {"n": 1, "mean": 20, "max": 20}})
        MD.note("d", "X", "yahoo", rows[:1], 1000 + 300 + MD.LAG_MAX + 1)
        self.assertNotIn("yahoo", MD.lag_summary("d"))

    def test_eod_writes_the_comparison_and_a_perfect_copy_matches(self):
        root = os.path.join(self.tmp, "t")
        doc = MD.eod(StubData(), E, ["TSLA"], DAY, E.read_config(CFG), root, log=lambda *_: None)
        v = doc["symbols"]["TSLA"]
        self.assertEqual((v["sip"]["close_mean"], v["sip"]["missing"], v["sip"]["same_entry"], v["iex"]["or_high_diff"]), (0.0, 0, True, 0))
        self.assertEqual(v["yahoo"]["trigger"]["status"], "triggered")
        self.assertEqual(v["full_days"], {"yahoo": 59, "sip": 59})
        with open(MD.path_of(root, DAY)) as fh:
            self.assertEqual(json.load(fh)["symbols"]["TSLA"]["sip"]["same_entry"], True)

    def test_a_different_feed_is_measured_not_hidden(self):
        doc = MD.eod(StubData(shift=0.07), E, ["TSLA"], DAY, E.read_config(CFG), os.path.join(self.tmp, "t"), log=lambda *_: None)
        self.assertEqual(doc["symbols"]["TSLA"]["sip"]["close_mean"], 7.0)

    def test_alpaca_down_writes_nothing_and_raises_nothing(self):
        root = os.path.join(self.tmp, "t")
        doc = MD.eod(StubData(fail=B.BrokerError("network: down")), E, ["TSLA"], DAY, E.read_config(CFG), root, log=lambda *_: None)
        self.assertIn("error", doc["symbols"]["TSLA"])
        self.assertFalse(os.path.exists(MD.path_of(root, DAY)))
        MD.live(StubData(fail=B.BrokerError("network: down")), E, ["TSLA", "NVDA"], "d", 0, log=lambda *_: None)

    def test_eod_waits_for_the_data_to_be_old_enough_and_runs_once(self):
        sess = E.session(DAY)
        root = os.path.join(self.tmp, "t")
        self.assertFalse(MD.eod_due(root, datetime.datetime(2026, 10, 19, 16, 10), sess, E))
        self.assertTrue(MD.eod_due(root, datetime.datetime(2026, 10, 19, 16, 25), sess, E))
        MD.eod(StubData(), E, ["TSLA"], DAY, E.read_config(CFG), root, log=lambda *_: None)
        self.assertFalse(MD.eod_due(root, datetime.datetime(2026, 10, 19, 16, 30), sess, E))

    def test_the_runner_shadow_pass_never_raises_through_the_decision_path(self):
        R.shadow(StubData(fail=B.BrokerError("x")), ["TSLA"], datetime.datetime(2026, 10, 19, 10, 30), self.tmp, CFG, log=lambda *_: None)


class Words(unittest.TestCase):
    DOC = {"symbols": {"TSLA": {"yahoo": {"bars": 78}, "full_days": {"yahoo": 59, "sip": 60},
                                "sip": {"close_mean": 1.5, "or_high_diff": 2, "missing": 0, "same_entry": True},
                                "iex": {"close_mean": 9.0, "or_high_diff": 14, "missing": 3, "same_entry": False}},
                         "NVDA": {"error": "x"}},
           "lag": {"yahoo": {"mean": 40}, "iex": {"mean": 12}}}

    def test_plain_spanish_without_jargon(self):
        t = N.shadow_text(self.DOC)
        self.assertIn("1 de 1 valores", t)
        self.assertIn("0 de 1 valores", t)
        self.assertIn("Yahoo 40 s", t)
        for jargon in ("IEX", "SIP", "OHLC", "feed"):
            self.assertNotIn(jargon, t)

    def test_no_data_no_block(self):
        self.assertEqual(N.shadow_text(None), "")
        self.assertEqual(N.shadow_text({"symbols": {"A": {"error": "x"}}}), "")


if __name__ == "__main__":
    unittest.main()
