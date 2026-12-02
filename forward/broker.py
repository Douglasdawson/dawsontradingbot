"""Alpaca PAPER broker for the forward test (stdlib only).

Safety by construction: the base URL below is fixed to Alpaca's paper endpoint, the
keys come from the environment, and check() refuses any account whose number does
not start with "PA" (paper). There is no code path to a live account. Nothing here
runs unless FORWARD_EXECUTE=alpaca-paper and both keys are set.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://paper-api.alpaca.markets"
SWITCH = "alpaca-paper"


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
        except (urllib.error.URLError, OSError) as e:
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
        """-> {"ok": bool, "equity": float|None, "error": str}. Only a paper, active account passes."""
        try:
            a = self._ok("GET", "/v2/account")
        except BrokerError as e:
            return {"ok": False, "equity": None, "error": str(e)}
        err = ""
        if not str(a.get("account_number", "")).startswith("PA"):
            err = "not a paper account"
        elif a.get("status") != "ACTIVE":
            err = "account status %s" % a.get("status")
        elif a.get("trading_blocked") or a.get("account_blocked"):
            err = "trading blocked"
        return {"ok": not err, "equity": float(a["equity"]) if a.get("equity") else None, "error": err}

    # ------------------------------------------------------------ orders

    def submit(self, order, day, sym):
        """order = one entry of trader-budget's orders.json (place_stock_order fields).
        Idempotent through client_order_id. -> broker dict for the journal row."""
        cid = "fwd-%s-%s" % (day, sym)
        body = {"symbol": order["symbol"], "side": order["side"], "qty": str(order["qty"]), "type": order["type"],
                "time_in_force": order["time_in_force"], "client_order_id": cid}
        if order["type"] == "limit":
            body["limit_price"] = order["limit_price"]
        if order.get("order_class") == "bracket":
            body.update(order_class="bracket", take_profit={"limit_price": order["take_profit_limit_price"]},
                        stop_loss={"stop_price": order["stop_loss_stop_price"]})
        code, data = self._req("POST", "/v2/orders", body)
        if code == 422 and "client_order_id" in str((data or {}).get("message", "")):
            code, data = self._req("GET", "/v2/orders:by_client_order_id", query={"client_order_id": cid})
        if code >= 300 or not data:
            raise BrokerError("POST /v2/orders -> %s %s" % (code, (data or {}).get("message", "")))
        return {"id": data["id"], "client_order_id": cid, "status": data.get("status"), "qty": data.get("qty"),
                "submitted_at": data.get("submitted_at")}

    def flatten(self, sym):
        """Cancel the symbol's open orders and close its position. -> True when nothing is left to close."""
        for o in self._ok("GET", "/v2/orders", query={"status": "open", "symbols": sym}) or []:
            self._req("DELETE", "/v2/orders/%s" % o["id"])
        time.sleep(1)                       # let the cancels release the shares
        code, data = self._req("DELETE", "/v2/positions/%s" % sym)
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


def _f(x):
    return float(x) if x not in (None, "") else None
