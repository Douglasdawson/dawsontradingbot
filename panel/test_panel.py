import base64
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import panel as P  # noqa: E402


def get(port, path, user=None, pw=None):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path))
    if pw is not None:
        req.add_header("Authorization", "Basic " + base64.b64encode(("%s:%s" % (user, pw)).encode()).decode())
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.headers.get("Content-Type"), r.read()
    except urllib.error.HTTPError as e:
        try:
            return e.code, e.headers.get("Content-Type"), e.read()
        finally:
            e.close()


class Panel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cwd = os.getcwd()
        os.chdir(self.tmp)                       # the container starts the panel from somewhere else: assets must not depend on the cwd
        self.addCleanup(os.chdir, self.cwd)
        self.saved = (P.TRADER_DIR, P.PASSWORD, P.USER, P.REQUIRE_HEARTBEAT)
        self.addCleanup(lambda: (setattr(P, "TRADER_DIR", self.saved[0]), setattr(P, "PASSWORD", self.saved[1]),
                                 setattr(P, "USER", self.saved[2]), setattr(P, "REQUIRE_HEARTBEAT", self.saved[3])))
        P.TRADER_DIR = os.path.join(self.tmp, "trader")
        os.makedirs(P.TRADER_DIR)
        P.PASSWORD, P.USER, P.REQUIRE_HEARTBEAT = "", "ivan", False
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), P.Handler)
        self.addCleanup(self.srv.server_close)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.shutdown)
        self.port = self.srv.server_address[1]

    def test_index_and_assets_load_from_any_cwd(self):
        code, ctype, body = get(self.port, "/")
        self.assertEqual((code, ctype), (200, "text/html; charset=utf-8"))
        self.assertIn(b'/static/app.js', body)
        self.assertEqual(get(self.port, "/static/app.js")[:2], (200, "text/javascript; charset=utf-8"))
        self.assertEqual(get(self.port, "/static/app.css")[:2], (200, "text/css; charset=utf-8"))

    def test_journal_tolerates_a_half_written_last_line_and_flags_a_broken_middle_one(self):
        jp = os.path.join(P.TRADER_DIR, "journal.jsonl")
        with open(jp, "w") as fh:
            fh.write('{"date": "2026-01-02"}\n{"date": "2026-01-')
        j = json.loads(get(self.port, "/api/state")[2])["files"]["journal"]
        self.assertEqual((len(j["data"]), j["bad"]), (1, 0))
        with open(jp, "w") as fh:
            fh.write('{"date": "2026-01-02"}\nnot json\n{"date": "2026-01-03"}\n')
        j = json.loads(get(self.port, "/api/state")[2])["files"]["journal"]
        self.assertEqual((len(j["data"]), j["bad"]), (2, 1))

    def test_pages_carry_hardening_headers(self):
        req = urllib.request.Request("http://127.0.0.1:%d/" % self.port)
        with urllib.request.urlopen(req, timeout=5) as r:
            self.assertEqual(r.headers["X-Frame-Options"], "DENY")
            self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
            self.assertIn("default-src 'self'", r.headers["Content-Security-Policy"])

    def test_only_the_allowlisted_assets_are_served(self):
        for path in ("/static/../panel.py", "/static/index.html", "/static/", "/static/test_panel.py", "/panel.py", "/nope"):
            self.assertEqual(get(self.port, path)[0], 404, path)

    def test_basic_auth_guards_everything_but_healthz(self):
        P.PASSWORD = "s3cret-é"
        for path in ("/", "/static/app.js", "/api/state"):
            self.assertEqual(get(self.port, path)[0], 401, path)
            self.assertEqual(get(self.port, path, "ivan", "wrong")[0], 401, path)
            self.assertEqual(get(self.port, path, "ivan", "s3cret-é")[0], 200, path)
        self.assertEqual(get(self.port, "/healthz")[0], 200)

    def test_healthz_follows_the_runner_heartbeat(self):
        P.REQUIRE_HEARTBEAT = True
        self.assertEqual(get(self.port, "/healthz")[0], 503)
        hb = os.path.join(P.TRADER_DIR, "heartbeat.json")
        with open(hb, "w") as fh:
            json.dump({"at": "x", "ticks": 1}, fh)
        self.assertEqual(get(self.port, "/healthz")[0], 200)
        old = time.time() - P.HEARTBEAT_MAX_AGE - 5
        os.utime(hb, (old, old))
        self.assertEqual(get(self.port, "/healthz")[0], 503)

    def test_state_shape_and_missing_files_are_null(self):
        with open(os.path.join(P.TRADER_DIR, "config.json"), "w") as fh:
            json.dump({"budget": 5000, "sec_user_agent": "someone@example.com"}, fh)
        code, ctype, body = get(self.port, "/api/state")
        doc = json.loads(body)
        self.assertEqual((code, ctype), (200, "application/json"))
        self.assertEqual(set(doc), {"files", "server_time", "dir", "heartbeat_max_age", "paths", "symbols", "marcador"})
        self.assertEqual(doc["heartbeat_max_age"], P.HEARTBEAT_MAX_AGE)
        self.assertEqual(doc["paths"]["risk"], "state/risk.json")
        self.assertIn("TSLA", doc["symbols"])          # forward/symbols.txt, comments stripped
        self.assertNotIn("GOOGL", [t for t in doc["symbols"] if t.startswith("(")])
        self.assertIsNone(doc["files"]["journal"])
        self.assertEqual(doc["files"]["config"]["data"], {"budget": 5000})   # the contact line never leaves the server
        self.assertIsNone(doc["files"]["coverage"])
        self.assertEqual(doc["paths"]["coverage"], "coverage.json")
        self.assertEqual(doc["marcador"]["sessions_goal"], 10)   # no journal: the scoreboard exists and is empty, never an error
        self.assertEqual(doc["marcador"]["blocks"], [])

    def test_effective_config_gets_the_same_contact_scrub(self):
        with open(os.path.join(P.TRADER_DIR, "config.effective.json"), "w") as fh:
            json.dump({"budget": 100020.11, "max_exposure_usd": 10002.01, "sec_user_agent": "someone@example.com"}, fh)
        body = get(self.port, "/api/state")[2]
        self.assertEqual(json.loads(body)["files"]["effective"]["data"], {"budget": 100020.11, "max_exposure_usd": 10002.01})
        self.assertNotIn(b"someone@example.com", body)

    def test_marcador_splits_codes_attributes_no_signal_rows_by_date_and_serves_coverage(self):
        rows = [{"date": "2026-12-01", "symbol": "OLD", "status": "settled", "R": 1.0, "pnl": 1.0, "outcome": "target"},   # before the test
                {"date": "2026-12-02", "symbol": "A", "status": "settled", "R": 1.0, "pnl": 10.0, "outcome": "target", "entry_at": "2026-12-02T14:40:00Z",
                 "run": {"code": "c1"}, "tm": {"p_target": 0.4}, "broker": {"id": "x", "status": "filled", "R": 1.0, "pnl": 9.0}},
                {"date": "2026-12-02", "symbol": "B", "status": "no_trade"},                                               # no `run`: takes c1 by date
                {"date": "2026-12-03", "symbol": "C", "status": "settled", "R": -1.0, "pnl": -10.0, "outcome": "stop", "entry_at": "2026-12-03T14:40:00Z",
                 "run": {"code": "c2"}, "tm": {"p_target": 0.3}, "broker": {"id": "y", "status": "filled", "R": -1.0, "pnl": -11.0}}]
        with open(os.path.join(P.TRADER_DIR, "journal.jsonl"), "w") as fh:
            fh.write("\n".join(json.dumps(r) for r in rows) + "\n")
        with open(os.path.join(P.TRADER_DIR, "coverage.json"), "w") as fh:
            json.dump({"2026-12-02": 365, "_expected_2026-12-02": 395, "2026-12-03": 395, "_expected_2026-12-03": 395}, fh)
        doc = json.loads(get(self.port, "/api/state")[2])
        m = doc["marcador"]
        self.assertNotIn("error", m)
        self.assertEqual(m["excluded_rows"], 1)
        self.assertEqual([(b["code"], b["trades"]) for b in m["blocks"]], [("c1", 1), ("c2", 1)])
        self.assertEqual(sorted(m["blocks"][0]["days"]), ["2026-12-02"])
        self.assertEqual(doc["files"]["coverage"]["data"]["2026-12-02"], 365)
        self.assertEqual(m["blocks"][0]["code"], "c1")


if __name__ == "__main__":
    unittest.main()
