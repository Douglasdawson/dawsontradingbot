#!/usr/bin/env python3
"""Per-trade autopsy of the forward test: every journaled (day, symbol) walked backwards, from the money to the first bar.

    python3 tools/autopsy.py build SNAPSHOT OUT.json     # facts + consistency checks (exit 1 when one fails)
    python3 tools/autopsy.py report OUT.json             # Markdown tables for docs/
    python3 tools/autopsy.py page OUT.json tools/autopsy_page.html [NOTES.json] > page.html

SNAPSHOT is a read-only copy: vol/ (the runner's volume: journal.jsonl, days/, shadow/, config.json), yahoo/5m and
yahoo/1m (<SYM>.json chart files) and alpaca/alpaca.json (orders with legs, activities, and the market's quote and
last trade at each instant of every trade). Nothing here talks to the network or to the broker, and nothing here can
change a decision: it only reads what the runner left behind. Standard library only.
"""
import calendar
import datetime
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "forward"))
import runner as R  # noqa: E402  (settle, day_bars: the simulator's own rule, not a copy of it)

E = R.E
OR_BARS = 3                                 # 15-minute opening range = the first three 5-minute bars


def ts(s):
    """RFC 3339 (Alpaca sends nanoseconds) -> epoch seconds."""
    s, frac = s.rstrip("Z"), 0.0
    if "." in s:
        s, f = s.split(".")
        frac = float("0." + f)
    return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%S")) + frac


def et(t):
    """epoch -> New York 'HH:MM:SS'."""
    return E.to_eastern(E.utc_of(int(t))).strftime("%H:%M:%S") if t is not None else None


def _json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def load(snap):
    with open(os.path.join(snap, "vol", "journal.jsonl"), encoding="utf-8") as fh:
        rows = [json.loads(x) for x in fh if x.strip()]
    return {"rows": rows, "snap": snap, "cfg": _json(os.path.join(snap, "vol", "config.json"), {}),
            "alp": _json(os.path.join(snap, "alpaca", "alpaca.json"), {"orders": [], "marks": {}, "activities": []}),
            "charts": {}}


def chart(S, iv, sym):
    key = (iv, sym)
    if key not in S["charts"]:
        p = os.path.join(S["snap"], "yahoo", iv, sym + ".json")
        S["charts"][key] = E.parse_chart(E.read_text(p), sym) if os.path.exists(p) else {"bars": []}
    return S["charts"][key]


def day_1m(S, sym, day):
    """The day's regular-session 1-minute bars, oldest first."""
    lo = E.ts_of(E.eastern_to_utc(datetime.datetime.combine(day, datetime.time(9, 30))))
    return [b for b in chart(S, "1m", sym)["bars"] if lo <= b["t"] < lo + 390 * 60]


def split_slippage(row, m, fill):
    """fill - entry, in the four places it can come from (dollars a share, positive = worse)."""
    if not m:
        return None
    b0, s = m["bar_close"], m["submitted"]
    mid0, mid_s = (b0["bid"] + b0["ask"]) / 2, (s["bid"] + s["ask"]) / 2
    return {"data": round(mid0 - row["entry"], 4),          # Yahoo's close of the bar vs the market at that second
            "delay": round(mid_s - mid0, 4),                # what the price did until the order left
            "half_spread": round(s["ask"] - mid_s, 4),      # buying at the ask
            "during_fill": round(fill - s["ask"], 4),       # the seconds the order took, or depth
            "spread_at_submit": round(s["ask"] - s["bid"], 4)}


def excursion(bars, t0, t1, ref, stop, target, width=60):
    """Best and worst price while the trade was on. bars: 1-minute (or 5-minute with width=300)."""
    inside = [b for b in bars if b["t"] + width > t0 and b["t"] < t1]
    if not inside:
        return None
    hi, lo = max(b["h"] for b in inside), min(b["l"] for b in inside)
    return {"best": round(hi - ref, 4), "worst": round(lo - ref, 4),
            "to_target": round((hi - ref) / (target - ref), 3) if target > ref else None,
            "to_stop": round((ref - lo) / (ref - stop), 3) if ref > stop else None,
            "minutes": round((t1 - t0) / 60, 1)}


def real_side(S, row):
    """What Alpaca did with this row's order. -> dict, or None when nothing reached the broker."""
    b = row.get("broker") or {}
    buys = [o for o in S["alp"]["orders"] if o.get("client_order_id") == b.get("cid") and o.get("status") == "filled"]
    if not buys:
        return None
    buy, sym, d = buys[0], row["symbol"], row["date"]
    fill, qty = float(buy["filled_avg_price"]), float(buy["filled_qty"])
    m = S["alp"]["marks"].get("%s %s" % (d, sym)) or {}
    t_bar, t_dec, t_sub, t_fill = ts(row["entry_at"]), ts(row["decided_at"]), ts(buy["submitted_at"]), ts(buy["filled_at"])
    out = {"qty": qty, "fill": fill, "slippage": round(fill - row["entry"], 4), "split": split_slippage(row, m, fill),
           "times": {"bar_close": et(t_bar), "decided": et(t_dec), "submitted": et(t_sub), "filled": et(t_fill)},
           "delay_s": {"bar_to_decided": round(t_dec - t_bar, 1), "decided_to_submitted": round(t_sub - t_dec, 1),
                       "submitted_to_filled": round(t_fill - t_sub, 1), "total": round(t_fill - t_bar, 1)},
           "value": round(fill * qty, 2), "risk_real": round((fill - row["stop"]) * qty, 2)}
    leg = [x for x in buy.get("legs") or [] if x.get("status") == "filled"]
    if leg:
        x = leg[0]
        px, t_out = float(x["filled_avg_price"]), ts(x["filled_at"])
        how = "target" if x["type"] == "limit" else "stop"
        want = float(x.get("limit_price") or x.get("stop_price"))
        out["exit"] = {"how": how, "price": px, "time": et(t_out), "order_price": want, "past_order": round(px - want, 4)}
    else:
        sells = [o for o in S["alp"]["orders"] if o["symbol"] == sym and o["side"] == "sell" and o["type"] == "market"
                 and o["status"] == "filled" and o["created_at"][:10] == d]
        if not sells:
            return dict(out, exit=None)
        x = sells[-1]
        px, t_out = float(x["filled_avg_price"]), ts(x["filled_at"])
        due = E.ts_of(E.eastern_to_utc(datetime.datetime.combine(datetime.date.fromisoformat(d),
                                                                   E.parse_hhmm(row["until"], "until"))))
        cancels = sorted(ts(y["canceled_at"]) for y in buy.get("legs") or [] if y.get("canceled_at"))
        first = m.get("first_cancel") or {}
        out["exit"] = {"how": "close", "price": px, "time": et(t_out), "due": et(due),
                       "first_try": et(cancels[0]) if cancels else None,
                       "legs_cancelled": [et(c) for c in cancels], "late_s": round(t_out - due, 1),
                       "retry_s": round(ts(x["submitted_at"]) - cancels[0], 1) if cancels else None,
                       "bid_at_first_try": first.get("bid"),
                       # a market sell at the first try would have hit that bid
                       "retry_cost": round((first["bid"] - px) * qty, 2) if first.get("bid") else None}
    out["exit"]["t"] = t_out
    out["pnl"] = round((px - fill) * qty, 2)
    out["R"] = round((px - fill) / (fill - row["stop"]), 2) if fill > row["stop"] else None
    out["life"] = excursion(day_1m(S, sym, datetime.date.fromisoformat(d)), t_fill, t_out, fill, row["stop"], row["target"])
    out["t_fill"] = t_fill
    return out


def cfg_of(S, row):
    """The limits one decision was sized with: the snapshot's config.json, or, from the day the capital became the account's
    equity (the row carries `capital`), the same percentages of that capital."""
    c = dict(S["cfg"])
    cap = row.get("capital")
    if cap:
        c.update(budget=cap, max_loss_per_trade_usd=round(cap * R.RISK_PCT / 100, 2), max_position_pct=R.POSITION_PCT,
                 max_order_usd=round(cap * R.ORDER_PCT / 100, 2))
    return c


def record(S, row):
    d, sym = row["date"], row["symbol"]
    day = datetime.date.fromisoformat(d)
    b5 = R.day_bars(chart(S, "5m", sym), day)
    rec = {"date": d, "symbol": sym, "status": row["status"], "reason": row.get("reason") or "", "checks": [],
           "bars": [[k, b5[k]["o"], b5[k]["h"], b5[k]["l"], b5[k]["c"]] for k in sorted(b5) if 0 <= k < 78]}
    if b5:
        first, last = b5[min(b5)], b5[max(b5)]
        rec["day_move"] = round((last["c"] / first["o"] - 1) * 100, 2)

    def check(name, ok, detail=""):
        rec["checks"].append({"name": name, "ok": bool(ok), "detail": detail})

    rng = [b5[k] for k in range(OR_BARS) if k in b5]
    if len(rng) == OR_BARS:
        rec["range_now"] = {"high": round(max(x["h"] for x in rng), 2), "low": round(min(x["l"] for x in rng), 2)}
    if row["status"] == "no_trade":
        if "range_now" in rec:
            # closes that could have triggered: bars that start at 09:45 or later and close by the last entry time
            h, m = (int(x) for x in S["cfg"].get("no_entries_after", "15:30").split(":"))
            last_slot = (h * 60 + m - 570) // 5 - 1
            closes = [b5[k]["c"] for k in b5 if OR_BARS <= k <= last_slot]
            if closes:
                best = max(closes)
                rec["near"] = {"best_close": round(best, 2), "gap": round(best - rec["range_now"]["high"], 2),
                               "gap_pct": round((best / rec["range_now"]["high"] - 1) * 100, 2)}
        return rec

    ddir = os.path.join(S["snap"], "vol", "days", d, sym)
    entry, plan = _json(os.path.join(ddir, "entry.json"), {}), _json(os.path.join(ddir, "plan.json"), {})
    order = (_json(os.path.join(ddir, "orders.json"), {}).get("orders") or [{}])[0]
    risk = _json(os.path.join(ddir, "risk.json"), {})
    verdict = (risk.get("results") or [{}])[0]
    tm = _json(os.path.join(ddir, "tm.json"), {})
    sh = (_json(os.path.join(S["snap"], "vol", "shadow", d + ".json"), {}).get("symbols") or {}).get(sym) or {}
    orr = row["opening_range"]
    rps = row["risk_per_share"]
    rec.update({
        "entry": row["entry"], "stop": row["stop"], "target": row["target"], "shares": row["shares"],
        "entry_time": row["entry_time"], "entry_bar": row["entry_bar"], "until": row["until"], "range": orr,
        "signal": {"bar_start": entry.get("bar_start"), "close": row["entry"], "level": orr["high"],
                   "margin": round(row["entry"] - orr["high"], 2), "margin_of_risk": round((row["entry"] - orr["high"]) / rps, 3)},
        "plan": {"stop_rule": plan.get("stop_label"), "stop_detail": plan.get("stop_detail"), "target_r": plan.get("target_r"),
                 "risk_per_share": rps, "risk_pct_of_price": round(rps / row["entry"] * 100, 2)},
        "tm": dict(row.get("tm") or {}, verdict=tm.get("verdict"), hist=row.get("hist")),
        "size": {"shares": row["shares"], "why": order.get("why"), "value": round(row["shares"] * row["entry"], 2),
                 "max_loss": row.get("max_loss"),
                 "if_only_loss_cap": int(cfg_of(S, row)["max_loss_per_trade_usd"] // rps) if cfg_of(S, row).get("max_loss_per_trade_usd") else None},
        "risk": {"verdict": row.get("verdict"), "info": verdict.get("info"), "cash_after": risk.get("cash_after"),
                 "saw_today": risk.get("today")},
        "data": {f: {"same_entry": sh[f].get("same_entry"), "at": sh[f]["trigger"].get("at"), "price": sh[f]["trigger"].get("price")}
                 for f in ("sip", "iex") if f in sh},
    })
    check("opening range = first three Yahoo bars (as served today)", rec.get("range_now") == orr,
          "recorded %s, today %s" % (orr, rec.get("range_now")))
    mid = (orr["high"] + orr["low"]) / 2
    check("stop = range midpoint, rounded down to the cent", abs(row["stop"] - int(mid * 100 + 1e-6) / 100) < 0.005,
          "midpoint %.4f, stop %s" % (mid, row["stop"]))
    check("target = entry + 2 x risk", abs(row["target"] - (row["entry"] + 2 * rps)) < 0.011,
          "entry %s + 2 x %s = %.2f, target %s" % (row["entry"], rps, row["entry"] + 2 * rps, row["target"]))
    check("signal bar closed above the range high", row["entry"] > orr["high"], "%s > %s" % (row["entry"], orr["high"]))
    c = cfg_of(S, row)
    check("planned loss within the per-trade cap", (row.get("max_loss") or 0) <= c.get("max_loss_per_trade_usd", 1e9) + 1e-9,
          "%s <= %s" % (row.get("max_loss"), c.get("max_loss_per_trade_usd")))
    cap = c.get("budget", 0) * c.get("max_position_pct", 100) / 100
    check("position within the position cap and the order cap", rec["size"]["value"] <= min(cap, c.get("max_order_usd", 1e9)) + 1e-9,
          "%.2f <= min(%.0f, %s)" % (rec["size"]["value"], cap, c.get("max_order_usd")))
    check("entry inside the entry window", c.get("no_entries_before", "00:00") <= row["entry_time"] <= c.get("no_entries_after", "23:59"),
          "%s in %s-%s" % (row["entry_time"], c.get("no_entries_before"), c.get("no_entries_after")))

    again = R.settle(row, b5)                       # the simulator's own rule on the bars Yahoo serves today
    if row["status"] == "blocked":
        rec["hypothetical"] = again and {k: again[k] for k in ("outcome", "exit_price", "R", "pnl")}
        return rec
    rec["sim"] = {"outcome": row.get("outcome"), "exit_price": row.get("exit_price"), "R": row.get("R"), "pnl": row.get("pnl")}
    if again:
        check("simulated result repeats on today's Yahoo bars",
              (again["outcome"], again["exit_price"]) == (row.get("outcome"), row.get("exit_price")),
              "journal %s %s, today %s %s" % (row.get("outcome"), row.get("exit_price"), again["outcome"], again["exit_price"]))
    real = real_side(S, row)
    if not real:                                    # simulated only (before the broker was connected)
        lo = E.ts_of(E.eastern_to_utc(datetime.datetime.combine(day, datetime.time(9, 30))))
        t0 = lo + (row["entry_bar"] + 1) * 300
        slots = [k for k in sorted(b5) if k > row["entry_bar"]]
        end = next((k for k in slots if (row["outcome"] == "stop" and b5[k]["l"] <= row["stop"])
                    or (row["outcome"] == "target" and b5[k]["h"] >= row["target"])), row["last_slot"])
        rec["sim"]["exit_time"] = et(lo + (end + 1) * 300)
        rec["life"] = excursion([dict(b5[k], t=lo + k * 300) for k in slots], t0, lo + (end + 1) * 300,
                                row["entry"], row["stop"], row["target"], 300)
        return rec
    rec["real"] = real
    x = real["exit"]
    if x:
        entry_gap = -(real["fill"] - row["entry"]) * real["qty"]
        sim_exit = row["entry"] + row["pnl"] / real["qty"]      # the journal rounds exit_price; its pnl is exact
        exit_gap = (x["price"] - sim_exit) * real["qty"]
        rec["gap"] = {"total": round(real["pnl"] - row["pnl"], 2), "entry": round(entry_gap, 2), "exit": round(exit_gap, 2)}
        check("entry gap + exit gap = Alpaca result - simulated result", abs(entry_gap + exit_gap - (real["pnl"] - row["pnl"])) < 0.03,
              "%.2f + %.2f vs %.2f" % (entry_gap, exit_gap, real["pnl"] - row["pnl"]))
        b = row["broker"]
        check("journal's Alpaca result = the orders' own prices", abs((b.get("pnl") or 0) - real["pnl"]) < 0.011,
              "journal %s, orders %s" % (b.get("pnl"), real["pnl"]))
        check("same kind of exit in the simulator and in Alpaca", x["how"] == row.get("outcome"),
              "simulator %s, Alpaca %s" % (row.get("outcome"), x["how"]))
        check("real loss within the per-trade cap", real["pnl"] >= -c.get("max_loss_per_trade_usd", 1e9) - 1e-9,
              "%.2f vs cap %s" % (real["pnl"], c.get("max_loss_per_trade_usd")))
        check("risk at the real fill within the per-trade cap", real["risk_real"] <= c.get("max_loss_per_trade_usd", 1e9) + 1e-9,
              "%.2f vs cap %s (planned %s)" % (real["risk_real"], c.get("max_loss_per_trade_usd"), row.get("max_loss")))
        if x["how"] == "close":
            # the pass itself starts up to a minute after flat_by (the runner polls every 60 s): what the broker owes is no second pass
            check("flat-by close sold in the same pass as its first try (within 40 s)", (x["retry_s"] or 0) <= 40,
                  "sold %s, first try %s, due %s (%.0f s after it)" % (x["time"], x["first_try"], x["due"], x["late_s"]))
    return rec


def day_summary(S, d, recs):
    day = datetime.date.fromisoformat(d)
    out = {"date": d, "symbols": len(recs),
           "counts": {k: sum(1 for r in recs if r["status"] == k) for k in ("settled", "blocked", "no_trade")}}
    real = [r for r in recs if r.get("real") and r["real"].get("exit")]
    sims = [r for r in recs if r.get("sim")]
    out["sim_pnl"] = round(sum(r["sim"]["pnl"] or 0 for r in sims), 2)
    out["planned_risk"] = round(sum(r["size"]["max_loss"] or 0 for r in sims), 2)
    if real:
        out["real_pnl"] = round(sum(r["real"]["pnl"] for r in real), 2)
        edges = sorted([(r["real"]["t_fill"], r["real"]["value"]) for r in real] + [(r["real"]["exit"]["t"], -r["real"]["value"]) for r in real])
        cur = peak = n = peak_n = 0
        for _, v in edges:
            cur, n = cur + v, n + (1 if v > 0 else -1)
            if cur > peak:
                peak, peak_n = cur, n
        out["peak_exposure"] = {"usd": round(peak, 2), "positions": peak_n, "budget": S["cfg"].get("budget")}
        fills = [a for a in S["alp"]["activities"] if a.get("activity_type") == "FILL" and (a.get("transaction_time") or "")[:10] == d]
        cash = sum(float(a["qty"]) * float(a["price"]) * (1 if a["side"].startswith("sell") else -1) for a in fills)
        out["fills_cash"] = round(cash, 2)
        out["fees"] = round(sum(float(a["net_amount"]) for a in S["alp"]["activities"]
                                if a.get("activity_type") == "FEE" and a.get("date") == d), 2)
        out["check"] = {"name": "sum of the trades = cash from Alpaca's fills", "ok": abs(cash - out["real_pnl"]) < 0.02,
                        "detail": "%.2f vs %.2f" % (out["real_pnl"], cash)}
    out["market"] = {}
    for idx in ("SPY", "QQQ"):
        b = R.day_bars(chart(S, "5m", idx), day)
        if b:
            out["market"][idx] = {"move": round((b[max(b)]["c"] / b[min(b)]["o"] - 1) * 100, 2),
                                  "bars": [[k, b[k]["o"], b[k]["h"], b[k]["l"], b[k]["c"]] for k in sorted(b) if 0 <= k < 78]}
    sh = _json(os.path.join(S["snap"], "vol", "shadow", d + ".json"), {})
    out["lag"] = sh.get("lag")
    return out


def overall(days):
    """Sums over the trades that reached the broker (the simulated-only day stays out)."""
    real = [r for d in days for r in d["records"] if r.get("real") and r["real"].get("exit")]
    if not real:
        return {}
    parts = ("data", "delay", "half_spread", "during_fill")
    late = [r for r in real if r["real"]["exit"]["how"] == "close"]
    delays = sorted(r["real"]["delay_s"]["total"] for r in real)
    return {"trades": len(real), "real_pnl": round(sum(r["real"]["pnl"] for r in real), 2),
            "sim_pnl": round(sum(r["sim"]["pnl"] for r in real), 2),
            "winners": sum(1 for r in real if r["real"]["pnl"] > 0),
            "avg_R": round(sum(r["real"]["R"] for r in real) / len(real), 3),
            "exits": {k: sum(1 for r in real if r["real"]["exit"]["how"] == k) for k in ("target", "stop", "close")},
            "entry_cost": round(sum(r["real"]["slippage"] * r["real"]["qty"] for r in real), 2),
            "entry_cost_parts": {k: round(sum(r["real"]["split"][k] * r["real"]["qty"] for r in real if r["real"]["split"]), 2) for k in parts},
            "exit_gap": round(sum(r["gap"]["exit"] for r in real), 2),
            "delay_s": {"min": delays[0], "median": delays[len(delays) // 2], "max": delays[-1]},
            "flat_by": {"positions": len(late), "late": sum(1 for r in late if (r["real"]["exit"]["retry_s"] or 0) > 40),
                        "retry_cost": round(sum(r["real"]["exit"]["retry_cost"] or 0 for r in late), 2)},
            "bound_by_position_cap": sum(1 for r in real if "position cap" in (r["size"]["why"] or "")),
            "planned_risk": {"min": min(r["size"]["max_loss"] for r in real), "max": max(r["size"]["max_loss"] for r in real)},
            "thin_signals": sum(1 for r in real if r["signal"]["margin"] <= 0.05),
            "fees": round(sum(d.get("fees") or 0 for d in days), 2)}


def build(snap):
    S = load(snap)
    days = {}
    for row in S["rows"]:
        days.setdefault(row["date"], []).append(record(S, row))
    out = {"config": {k: S["cfg"].get(k) for k in ("budget", "max_position_pct", "max_order_usd", "max_loss_per_trade_usd",
                                                    "max_daily_loss_usd", "max_trades_per_day", "no_entries_before",
                                                    "no_entries_after", "flat_by")},
           "account": S["alp"].get("account"), "days": []}
    for d in sorted(days):
        recs = sorted(days[d], key=lambda r: (r.get("entry_time") or "99", r["symbol"]))
        out["days"].append(dict(day_summary(S, d, recs), records=recs))
    out["overall"] = overall(out["days"])
    failed = [(d["date"], r["symbol"], c) for d in out["days"] for r in d["records"] for c in r["checks"] if not c["ok"]]
    failed += [(d["date"], "-", d["check"]) for d in out["days"] if d.get("check") and not d["check"]["ok"]]
    out["failed"] = [{"date": a, "symbol": b, "name": c["name"], "detail": c["detail"]} for a, b, c in failed]
    return out


def pct(x):
    return "%+.0f %%" % (x * 100) if x is not None else "-"


def usd(x):
    return ("%+.2f $" % x).replace(".", ",") if x is not None else "-"


def report(doc):
    """Markdown tables, in the words the reports to the owner use (share of the risk, dollars in brackets)."""
    out = []
    for d in doc["days"]:
        out.append("### %s" % d["date"])
        if "real_pnl" in d:
            p = d["peak_exposure"]
            out.append("Alpaca %s, simulador %s, tasas %s. Riesgo planeado sumado %s. Pico de capital en uso: %s en %d posiciones "
                       "(presupuesto declarado %s $)." % (usd(d["real_pnl"]), usd(d["sim_pnl"]), usd(d["fees"]) if d["fees"] else "aún sin apuntar",
                                                          usd(d["planned_risk"]).lstrip("+"), usd(p["usd"]).lstrip("+"), p["positions"], p["budget"]))
        else:
            out.append("Solo simulado: %s." % usd(d["sim_pnl"]))
        out.append("")
        out.append("| Valor | Entrada | Acciones | Salida | Alpaca | Simulador | Desliz. entrada | Retraso | Estuvo del objetivo |")
        out.append("|---|---|---|---|---|---|---|---|---|")
        for r in d["records"]:
            if r["status"] == "no_trade":
                continue
            real, sim = r.get("real"), r.get("sim") or {}
            if r["status"] == "blocked":
                h = r.get("hypothetical") or {}
                out.append("| %s | %s | %s | bloqueada (límite diario) | - | hipotético %s (%s) | - | - | - |" % (
                    r["symbol"], r["entry_time"], r["shares"], pct(h.get("R")), usd(h.get("pnl"))))
                continue
            life = (real or r).get("life") or {}
            out.append("| %s | %s | %s | %s | %s | %s (%s) | %s | %s | %s |" % (
                r["symbol"], r["entry_time"], r["shares"],
                {"target": "objetivo", "stop": "parada", "close": "cierre 15:55"}.get((real or {}).get("exit", {}).get("how") or sim.get("outcome"), "-"),
                "%s (%s)" % (pct(real["R"]), usd(real["pnl"])) if real else "-",
                pct(sim.get("R")), usd(sim.get("pnl")),
                ("%+.2f $" % real["slippage"]).replace(".", ",") if real else "-",
                "%.0f s" % real["delay_s"]["total"] if real else "-",
                "%.0f %%" % (life["to_target"] * 100) if life.get("to_target") is not None else "-"))
        quiet = [r for r in d["records"] if r["status"] == "no_trade"]
        if quiet:
            out.append("")
            out.append("Sin entrada: " + "; ".join(
                "%s (mejor cierre %s frente al máximo del rango)" % (r["symbol"], ("%+.2f $" % r["near"]["gap"]).replace(".", ","))
                if r.get("near") else r["symbol"] for r in quiet) + ".")
        out.append("")
    if doc["failed"]:
        out.append("### Comprobaciones que no cuadran")
        for f in doc["failed"]:
            out.append("- %s %s: %s (%s)" % (f["date"], f["symbol"], f["name"], f["detail"]))
    return "\n".join(out) + "\n"


def page(doc, template, notes=None):
    """The report page: the template with the facts (bars rounded, quiet symbols without bars) and the notes inlined."""
    doc = json.loads(json.dumps(doc))
    for d in doc["days"]:
        for m in d.get("market", {}).values():
            m.pop("bars", None)
        for r in d["records"]:
            r["bars"] = [] if r["status"] == "no_trade" else [[b[0]] + [round(v, 2) for v in b[1:]] for b in r["bars"]]
            for k in ("t_fill",):
                (r.get("real") or {}).pop(k, None)
    doc["notes"] = notes or {}
    blob = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    return template.replace("/*DATA*/null", blob)


def main(argv):
    if len(argv) == 3 and argv[0] == "build":
        doc = build(argv[1])
        with open(argv[2], "w", encoding="utf-8") as fh:
            json.dump(doc, fh, separators=(",", ":"))
        for f in doc["failed"]:
            print("CHECK %s %s: %s (%s)" % (f["date"], f["symbol"], f["name"], f["detail"]))
        print("%d days, %d rows, %d checks failed" % (len(doc["days"]), sum(len(d["records"]) for d in doc["days"]), len(doc["failed"])))
        return 1 if doc["failed"] else 0
    if len(argv) == 2 and argv[0] == "report":
        sys.stdout.write(report(_json(argv[1])))
        return 0
    if len(argv) in (3, 4) and argv[0] == "page":
        with open(argv[2], encoding="utf-8") as fh:
            sys.stdout.write(page(_json(argv[1]), fh.read(), _json(argv[3], {}) if len(argv) == 4 else None))
        return 0
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
