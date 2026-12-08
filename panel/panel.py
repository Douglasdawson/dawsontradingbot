#!/usr/bin/env python3
"""Read-only local panel for the trader/ folder. Standard library only. Never places an order.

    python3 panel/panel.py                      # http://127.0.0.1:5070, reads ./trader
    python3 panel/panel.py --dir /path/trader --port 5070
    PANEL_PASSWORD=... python3 panel/panel.py --host 0.0.0.0 --port 80   # remote: Basic auth, user "ivan"

It only reads the JSON the trader-* skills write and re-reads it every few seconds,
so run the skills as usual and watch the steps fill in. Not financial advice.
"""

import argparse
import base64
import hmac
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
try:
    import marcador   # the scoreboard numbers live in one place (tools/marcador.py); the CLI prints the same
except ImportError:   # the panel must still start without it
    marcador = None

FILES = {
    "watchlist": "watchlist.json", "entry": "entry.json", "plan": "plan.json", "timemachine": "timemachine.json",
    "orders": "orders.json", "risk": "state/risk.json", "broker": "state/broker.json", "news": "state/news.json",
    "alerts": "alerts.json", "alerts_state": "state/alerts.json", "prices": "prices.json", "config": "config.json",
    "journal": "journal.jsonl", "heartbeat": "heartbeat.json", "watch": "watch.json",
    "coverage": "coverage.json", "effective": "config.effective.json",   # tick coverage per session; the limits the bot really applies
}
TRADER_DIR = "trader"
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")  # next to this file, never the cwd
ASSETS = {"app.css": "text/css; charset=utf-8", "app.js": "text/javascript; charset=utf-8"}  # allowlist: nothing else is served
PASSWORD = os.environ.get("PANEL_PASSWORD", "")
USER = os.environ.get("PANEL_USER", "ivan")
REQUIRE_HEARTBEAT = False
HEARTBEAT_MAX_AGE = 600  # seconds


def load(name):
    path = os.path.join(TRADER_DIR, FILES[name])
    try:
        with open(path, encoding="utf-8") as fh:
            if not path.endswith(".jsonl"):
                return {"data": json.load(fh), "mtime": os.path.getmtime(path)}
            lines = [l for l in fh if l.strip()]
        data, bad = [], 0
        for i, l in enumerate(lines):
            try:
                data.append(json.loads(l))
            except ValueError:
                bad += i < len(lines) - 1   # a half-written LAST line is just the runner mid-append
        return {"data": data, "mtime": os.path.getmtime(path), "bad": int(bad)}
    except (OSError, ValueError):  # missing or half-written: the next poll gets it
        return None


def watch_symbols():
    """The forward watchlist, so Hoy can list values before the runner's first tick of the day."""
    try:
        with open(os.path.join(HERE, "..", "forward", "symbols.txt"), encoding="utf-8") as fh:
            return [t.upper() for line in fh for t in line.split("#")[0].split()]
    except OSError:
        return []


def state():
    doc = {k: load(k) for k in FILES}
    for k in ("config", "effective"):   # effective is a copy of config with the dollar limits derived from the equity
        cfg = (doc.get(k) or {}).get("data")
        if isinstance(cfg, dict):
            cfg.pop("sec_user_agent", None)  # holds a name and email; the page has no use for it
    home = os.path.expanduser("~")
    shown = os.path.abspath(TRADER_DIR)
    now = time.time()
    sb = None
    if marcador:
        try:
            sb = marcador.summary({"server_time": now, "files": doc})
        except Exception as e:   # a scoreboard bug must not blank the rest of the panel; the page says it is unavailable
            sb = {"error": type(e).__name__}
    return {"files": doc, "server_time": now, "heartbeat_max_age": HEARTBEAT_MAX_AGE, "paths": FILES, "symbols": watch_symbols(), "marcador": sb,
            "dir": ("~" + shown[len(home):]) if shown.startswith(home + os.sep) else shown}


class Handler(BaseHTTPRequestHandler):
    server_version = "dawsontradingbot-panel"

    timeout = 15   # a stalled client must not hold a thread forever

    def _hardening(self):
        for k, v in (("X-Robots-Tag", "noindex"), ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                     ("Referrer-Policy", "no-referrer"),
                     ("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")):
            self.send_header(k, v)

    def _send(self, code, body, ctype):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self._hardening()
        self.end_headers()
        self.wfile.write(data)

    def _authed(self):
        if not PASSWORD:
            return True
        try:
            user, _, pw = base64.b64decode(self.headers.get("Authorization", "")[6:]).partition(b":")
        except ValueError:
            return False
        return hmac.compare_digest(user, USER.encode()) & hmac.compare_digest(pw, PASSWORD.encode())  # bytes: str compare raises on non-ASCII

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/healthz":  # no auth: the container's health check and Coolify call it
            hb = load("heartbeat")
            age = time.time() - hb["mtime"] if hb else None
            ok = not REQUIRE_HEARTBEAT or (age is not None and age < HEARTBEAT_MAX_AGE)
            self._send(200 if ok else 503, "ok" if ok else "runner heartbeat is stale or missing", "text/plain")
            return
        if not self._authed():
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="dawsontradingbot"')
            self.send_header("Content-Length", "0")
            self._hardening()
            self.end_headers()
            return
        if path == "/":
            self._asset("index.html", "text/html; charset=utf-8")
        elif path.startswith("/static/") and path[8:] in ASSETS:
            self._asset(path[8:], ASSETS[path[8:]])
        elif path == "/api/state":
            self._send(200, json.dumps(state()), "application/json")
        else:
            self._send(404, "not found", "text/plain")

    def _asset(self, name, ctype):
        try:
            with open(os.path.join(STATIC, name), "rb") as fh:
                self._send(200, fh.read(), ctype)
        except OSError:
            self._send(500, "missing panel/static/" + name, "text/plain")

    def log_message(self, *args):
        pass


def main():
    global TRADER_DIR, REQUIRE_HEARTBEAT
    p = argparse.ArgumentParser(description="Read-only panel for trader/. Not financial advice.")
    p.add_argument("--dir", default="trader")
    p.add_argument("--port", type=int, default=5070)
    p.add_argument("--host", default=os.environ.get("PANEL_HOST", "127.0.0.1"))
    p.add_argument("--require-heartbeat", action="store_true", help="/healthz fails when the runner's heartbeat is stale")
    a = p.parse_args()
    TRADER_DIR = a.dir
    REQUIRE_HEARTBEAT = a.require_heartbeat
    if a.host not in ("127.0.0.1", "localhost") and not PASSWORD:
        sys.exit("refusing to listen on %s without PANEL_PASSWORD: the files hold account limits" % a.host)
    srv = ThreadingHTTPServer((a.host, a.port), Handler)  # localhost by default
    print("Panel on http://%s:%d reading %s (read-only)" % (a.host, a.port, os.path.abspath(TRADER_DIR)))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
