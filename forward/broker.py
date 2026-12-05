"""Alpaca PAPER broker for the forward test (stdlib only).

Safety by construction: the base URL below is fixed to Alpaca's paper endpoint, the
keys come from the environment, and check() refuses any account whose number does
not start with "PA" (paper). There is no code path to a live account. Nothing here
runs unless FORWARD_EXECUTE=alpaca-paper and both keys are set.

The paper account is the bot's alone: sweep() closes every position and cancels every
order in it, so do not trade by hand in the same paper account.
"""
import http.client
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://paper-api.alpaca.markets"
SWITCH = "alpaca-paper"
FLATTEN_TRIES = 15       # closes attempted in one flatten: 1 s, then one every FLATTEN_PAUSE (about 30 s in all)
FLATTEN_PAUSE = 2        # seconds


class BrokerError(Exception):
    pass


def from_env(env=None):
    """An Alpaca client, or None when the switch or a key is missing."""
    env = os.environ if env is None else env
    if env.get("FORWARD_EXECUTE") != SWITCH or not env.get("ALPACA_API_KEY") or not env.get("ALPACA_SECRET_KEY"):
        return None
    return Alpaca(env["ALPACA_API_KEY"], env["ALPACA_SECRET_KEY"])


class Alpaca:
    def __init__(self, key, secret, base=BASE):
        self.base, self.h = base, {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret,
                                   "Content-Type": "application/json", "Accept": "application/json"}

    def _req(self, method, path, body=None, query=None):
        """-> (status, parsed json or None). Network trouble raises BrokerError."""
        url = self.base + path + ("?" + urllib.parse.urlencode(query) if query else "")
        req = urllib.request.Request(url, method=method, headers=self.h,
                                     data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                raw, code = r.read(), r.status
        except urllib.error.HTTPError as e:
            raw, code = e.read(), e.code
        except (urllib.error.URLError, OSError, http.client.HTTPException) as e:   # IncompleteRead, BadStatusLine...
            raise BrokerError("network: %s" % e)
        try:
            return code, (json.loads(raw) if raw else None)
        except ValueError:
            return code, None

    def _ok(self, method, path, body=None, query=None):
        code, data = self._req(method, path, body, query)
        if code >= 300:
            raise BrokerError("%s %s -> %s %s" % (method, path, code, (data or {}).get("message", "")))
        return data

    # ------------------------------------------------------------ guard

    def check(self):
        """-> {"ok", "equity", "error", "fatal"}. Only a paper, active account passes. fatal = an account
        answered and it is not a paper one: nothing may be done with it, not even closing positions.
        A network or API failure is not fatal (no new orders this pass, but flatten/reconcile still run)."""
        try:
            a = self._ok("GET", "/v2/account") or {}
        except BrokerError as e:
            return {"ok": False, "equity": None, "error": str(e), "fatal": False}
        err, fatal = "", False
        if not str(a.get("account_number", "")).startswith("PA"):
            err, fatal = "not a paper account", True
        elif a.get("status") != "ACTIVE":
            err = "account status %s" % a.get("status")
        elif a.get("trading_blocked") or a.get("account_blocked"):
            err = "trading blocked"
        try:
            equity = float(a["equity"]) if a.get("equity") else None
        except (TypeError, ValueError):
            equity = None
        return {"ok": not err, "equity": equity, "error": err, "fatal": fatal}

    # ------------------------------------------------------------ orders

    def submit(self, order, day, sym):
        """order = one entry of trader-budget's orders.json (place_stock_order fields).
        Idempotent through client_order_id. -> broker dict for the journal row."""
        cid = cid_of(day, sym)
        body = {"symbol": order["symbol"], "side": order["side"], "qty": str(order["qty"]), "type": order["type"],
                "time_in_force": order["time_in_force"], "client_order_id": cid}
        if order["type"] == "limit":
            body["limit_price"] = order["limit_price"]
        if order.get("order_class") == "bracket":
            body.update(order_class="bracket", take_profit={"limit_price": order["take_profit_limit_price"]},
                        stop_loss={"stop_price": order["stop_loss_stop_price"]})
        failure = None
        try:
            code, data = self._req("POST", "/v2/orders", body)
            if code >= 300 or not data:
                failure = BrokerError("POST /v2/orders -> %s %s" % (code, (data or {}).get("message", "")))
        except BrokerError as e:
            failure = e
        if failure:                         # a lost answer or a duplicate: the order may exist already
            data = self.find(cid)
            if not data:
                raise failure
        return summary(data, cid)

    def find(self, cid):
        """The order with this client_order_id, or None. -> raw Alpaca order dict."""
        code, data = self._req("GET", "/v2/orders:by_client_order_id", query={"client_order_id": cid})
        if code == 404:
            return None
        if code >= 300 or not data:
            raise BrokerError("GET order %s -> %s %s" % (cid, code, (data or {}).get("message", "")))
        return data

    def positions(self):
        """Open positions of the account. -> list of {symbol, qty}."""
        return [{"symbol": x.get("symbol"), "qty": x.get("qty")} for x in self._ok("GET", "/v2/positions") or []]

    def sweep(self):
        """Last resort before the bell: cancel every open order and close every position. -> positions closed."""
        data = self._ok("DELETE", "/v2/positions", query={"cancel_orders": "true"})
        return len(data or [])

    def flatten(self, sym):
        """Cancel the symbol's open orders and close its position. -> True when nothing is left to close."""
        for o in self._ok("GET", "/v2/orders", query={"status": "open", "symbols": sym}) or []:
            self._req("DELETE", "/v2/orders/%s" % o["id"])
        # The cancelled limit leg holds the shares for a while (11 to 21 s in the sessions of 2026-12-02..04) and the
        # close answers 403 until it lets go. Retry here: waiting for the next pass left the position a minute with no stop.
        # ponytail: one symbol at a time, so a fifth open position closes about 100 s in (its stop stays live meanwhile);
        # cancel every due symbol first in runner.flatten_due if that ever matters.
        for i in range(FLATTEN_TRIES):
            time.sleep(1 if i == 0 else FLATTEN_PAUSE)
            code, data = self._req("DELETE", "/v2/positions/%s" % sym)
            if code != 403:
                break
        if code == 404:
            return True                     # no position: the bracket already exited
        if code >= 300:
            raise BrokerError("DELETE position %s -> %s %s" % (sym, code, (data or {}).get("message", "")))
        return True

    def reconcile(self, order_id, sym, day):
        """What really happened. -> {status, fill_price, fill_qty, exit_price, exit_reason}."""
        o = self._ok("GET", "/v2/orders/%s" % order_id, query={"nested": "true"})
        out = {"status": o.get("status"), "fill_price": _f(o.get("filled_avg_price")), "fill_qty": _f(o.get("filled_qty"))}
        for leg in o.get("legs") or []:
            if leg.get("status") == "filled" and leg.get("filled_avg_price"):
                out.update(exit_price=_f(leg["filled_avg_price"]), exit_reason="target" if leg.get("type") == "limit" else "stop")
        if "exit_price" not in out and out["fill_qty"]:
            sells = [x for x in self._ok("GET", "/v2/orders", query={"status": "closed", "symbols": sym, "direction": "asc",
                                                                     "after": day + "T00:00:00Z"}) or []
                     if x.get("side") == "sell" and x.get("status") == "filled" and x.get("filled_avg_price")]
            if sells:
                out.update(exit_price=_f(sells[-1]["filled_avg_price"]), exit_reason="close")
        return out


def cid_of(day, sym):
    return "fwd-%s-%s" % (day, sym)


def summary(data, cid):
    return {"id": data["id"], "client_order_id": cid, "status": data.get("status"), "qty": data.get("qty"),
            "submitted_at": data.get("submitted_at")}


def _f(x):
    return float(x) if x not in (None, "") else None
