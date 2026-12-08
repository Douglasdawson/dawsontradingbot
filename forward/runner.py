#!/usr/bin/env python3
"""Forward test of the day-trader flow on a fixed list of tickers (simulated; optionally mirrored to Alpaca PAPER).

Every trading day, for each ticker: watch the opening-range breakout, and on a trigger run
the same chain a person would (exit plan -> Time Machine -> sizing -> risk check), write one
row per (date, ticker) to trader/journal.jsonl with the Time Machine's prediction, and after
the close settle the trade against the real 5-minute bars. Orders go to Alpaca's paper endpoint
only when FORWARD_EXECUTE=alpaca-paper and both keys are set (see broker.py); otherwise nothing is sent.

    python3 forward/runner.py daemon            # loop every 60 s (what the container runs)
    python3 forward/runner.py tick --now "2026-10-19 10:16" --offline DIR   # one pass, for tests

Data lives in $TRADER_HOME (default ./trader): journal.jsonl, heartbeat.json, days/<date>/<SYM>/.
Standard library only; reuses trader-entry (calendar, Yahoo, the ORB rule) and shells out to the
other skills' CLIs, so their behaviour is the original's.
"""

import argparse
import datetime
import glob
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import broker as B  # noqa: E402
import marketdata as MD  # noqa: E402
import notify as N  # noqa: E402


def _load(folder, name):
    spec = importlib.util.spec_from_file_location("fwd_" + name, os.path.join(ROOT, folder, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


E = _load("trader-entry", "entry")
SKILL = {k: os.path.join(ROOT, f, k_file) for k, (f, k_file) in {
    "exit": ("trader-exit", "exit.py"), "tm": ("trader-timemachine", "timemachine.py"),
    "size": ("trader-budget", "size.py"), "risk": ("trader-risk", "check.py")}.items()}
OPEN_MIN = 9 * 60 + 30
HEARTBEAT_MAX_AGE = 600
STALE_MIN = 6            # a trigger found later than this after its bar closed is journaled but never mirrored
SEND_TRIES = 5           # submit attempts per order (the client id makes them idempotent)
RECONCILE_TRIES = 20     # reconcile attempts after the settle
SWEEP_LEAD = 2           # minutes before the bell when the account is swept


def home():
    return os.environ.get("TRADER_HOME", "trader")


def read_symbols(path=None):
    path = path or os.path.join(HERE, "symbols.txt")
    with open(path, encoding="utf-8") as fh:
        return [t.upper() for line in fh for t in line.split("#")[0].split()]  # "#" starts a comment to end of line


# ---------------------------------------------------------------- journal (one row per date+symbol)

def journal_path(root):
    return os.path.join(root, "journal.jsonl")


def read_journal(root):
    """One bad line must not blind the watcher: it is set aside in journal.corrupt and skipped."""
    rows = {}
    try:
        with open(journal_path(root), encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                    rows[(r["date"], r["symbol"])] = r
                except (ValueError, KeyError, TypeError):
                    print("journal: skipped a bad line, kept in journal.corrupt", flush=True)
                    with open(os.path.join(root, "journal.corrupt"), "a", encoding="utf-8") as bad:
                        bad.write(line if line.endswith("\n") else line + "\n")
    except FileNotFoundError:
        pass
    return rows


def write_journal(root, rows):
    os.makedirs(root, exist_ok=True)
    tmp = journal_path(root) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        for k in sorted(rows):
            fh.write(json.dumps(rows[k], sort_keys=True) + "\n")
    os.replace(tmp, journal_path(root))


# ---------------------------------------------------------------- the chain

def _run(script, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ALPACA_", "PANEL_", "HC_", "TELEGRAM_"))}   # skills never see secrets
    try:
        p = subprocess.run([sys.executable, SKILL[script]] + [str(a) for a in args],
                           capture_output=True, text=True, cwd=ROOT, timeout=300, env=env)
    except subprocess.TimeoutExpired:
        return 124, "%s: timed out after 300 s" % script
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _why(out):
    """One line saying why a skill said no: the refusal in its JSON when it printed one, else its last line."""
    try:
        d = json.loads(out)
        r = ((d.get("sizing") or {}).get("refusal") or d.get("refusal") or d.get("error")) if isinstance(d, dict) else None
        if r:
            return str(r)[:200]
    except ValueError:
        pass
    lines = out.strip().splitlines()
    return (lines[-1] if lines else "no output")[:200]


def until_for(day, flat_by):
    """The replay/settle end: the flat-by time, or five minutes before an early close. -> ('HH:MM', last_slot)."""
    close = E.session(day)[1]
    close_min = close.hour * 60 + close.minute
    h, m = (int(x) for x in flat_by.split(":"))
    end = min(h * 60 + m, close_min - 5)       # an early close (13:00) flattens at 12:55, never at the bell
    return "%02d:%02d" % divmod(end, 60), (end - OPEN_MIN) // 5 - 1


def chain(sym, day, res, cfg_path, cfg, now_utc, root, offline, chart=None):
    """Trigger -> journal row. Everything is evaluated as of the trigger bar's close."""
    trig = res["trigger"]
    ddir = os.path.join(root, "days", day.isoformat(), sym)
    os.makedirs(ddir, exist_ok=True)
    p = lambda n: os.path.join(ddir, n)
    at = "%s %s" % (day.isoformat(), trig["close_time"])
    until, last = until_for(day, cfg.get("flat_by", "15:55"))
    row = {"date": day.isoformat(), "symbol": sym, "status": "blocked", "decided_at": E.iso(now_utc),
           "entry_time": trig["close_time"], "entry_bar": trig["bar_index"], "entry": trig["price"],
           "entry_at": E.iso(E.eastern_to_utc(datetime.datetime.combine(day, E.parse_hhmm(trig["close_time"], "entry")))),
           "until": until, "last_slot": last,
           "opening_range": {k: res["opening_range"][k] for k in ("high", "low")}}
    E.write_json(p("entry.json"), E.entry_doc(res, now_utc))
    if chart:                       # the exact bars this decision saw (Yahoo revises bars afterwards)
        E.write_json(p("bars.json"), {"fetched_at": E.iso(now_utc), "prev_close": chart.get("prev_close"),
                                      "data_time": chart.get("data_time"), "bars": chart["bars"]})
    rc, out = _run("exit", "plan", "--from", p("entry.json"), "--config", cfg_path, "--now", at,
                   "--write", p("plan.json"), "--json")
    if rc:
        return dict(row, reason="exit plan: " + _why(out))
    plan = _json(p("plan.json"))
    row.update(stop=plan["stop"], target=plan["target"], risk_per_share=plan["risk_per_share"])
    tm_args = ["run", "--plan", p("plan.json"), "--now", at, "--until", until, "--write", p("tm.json"), "--json"]
    if offline:
        tm_args += ["--offline", offline]
    rc, out = _run("tm", *tm_args)
    if rc:
        row["tm_error"] = _why(out)     # its own key: a PASS below resets `reason`
    else:
        tm = _json(p("tm.json"))
        mc, h = tm["mc"], tm["history"]
        row["tm"] = {k: mc.get(k) for k in ("p_target", "p_stop", "p_neither", "p_green", "avg_R",
                                            "replays", "seed", "pool_sessions", "until")}
        row["hist"] = {k: h.get(k) for k in ("sessions", "triggered", "target", "stop", "close", "avg_R")}
    rc, out = _run("size", "--plan", p("plan.json"), "--config", cfg_path, "--now", at,
                   "--write", p("orders.json"), "--json")
    if rc:
        return dict(row, reason="size: " + _why(out))
    order = _json(p("orders.json"))["orders"][0]
    shares = int(float(order.get("qty") or 0))
    loss_cap = _json(cfg_path).get("max_loss_per_trade_usd")
    per = plan["risk_per_share"] + SLIP          # the cap is checked on the planned price; the fill lands about SLIP above
    if loss_cap and shares and shares * per > loss_cap:
        cut = int(loss_cap // per)
        if cut < 1:
            return dict(row, reason="size: one share plus the %.2f slippage margin passes the %s loss cap" % (SLIP, loss_cap))
        doc = _json(p("orders.json"))
        doc["orders"][0].update(qty=str(cut), why=order.get("why", "") + " (cut from %d to %d shares for a %.2f slippage margin)" % (shares, cut, SLIP))
        doc["orders"][0]["plan"]["max_loss"] = round(cut * plan["risk_per_share"], 2)
        E.write_json(p("orders.json"), doc)
        row["shares_sized"] = shares
        shares = cut
    row["shares"] = shares
    rc, out = _run("risk", "--orders", p("orders.json"), "--config", cfg_path, "--state", p("state.json"),
                   "--now", at, "--today", day.isoformat(), "--out", p("risk.json"), "--json")
    verdict = _json(p("risk.json"))["results"][0] if os.path.exists(p("risk.json")) else {}
    row.update(verdict=verdict.get("verdict"), max_loss=verdict.get("max_loss"),
               risk_reasons=verdict.get("reasons") or [])
    if verdict.get("verdict") == "PASS":
        row.update(status="open", reason="")
    else:
        row["reason"] = "risk: " + "; ".join(row["risk_reasons"] or ["no verdict"])
    return row


# ---------------------------------------------------------------- settlement

def settle(row, bars):
    """The journaled trade walked bar by bar, as history_replay does: stop first, then
    target, else the close of the last bar. bars = {slot: {h, l, c}}. -> row updates."""
    e, s, t = row["entry"], row["stop"], row["target"]
    risk = e - s
    out = None
    for slot in range(row["entry_bar"] + 1, row["last_slot"] + 1):
        b = bars.get(slot)
        if not b:
            continue
        if b["l"] <= s:
            out = ("stop", s)
            break
        if b["h"] >= t:
            out = ("target", t)
            break
    if out is None:
        have = [k for k in bars if row["entry_bar"] < k <= row["last_slot"]]
        if row["last_slot"] not in bars and have:
            return None                      # the day's bars are not all in yet
        px = bars[row["last_slot"]]["c"] if row["last_slot"] in bars else e
        out = ("close", px)             # R from the raw close, like history_replay
    R = round((out[1] - e) / risk, 2)
    return {"status": "settled", "outcome": out[0], "exit_price": round(out[1], 2), "R": R,
            "pnl": round((out[1] - e) * (row.get("shares") or 0), 2)}


def day_bars(chart, day):
    day_open = datetime.datetime.combine(day, datetime.time(9, 30))
    bars = {}
    for b in chart["bars"]:
        if b["t"] % 300:
            continue
        et = E.to_eastern(E.utc_of(b["t"]))
        if et.date() == day:
            bars[int((et - day_open).total_seconds()) // 300] = b
    return bars


# ---------------------------------------------------------------- one pass

def phase_of(now_et, sess, before, cutoff):
    """Where the session is, in words the panel can show."""
    if not sess:
        return "closed"
    day = now_et.date()
    if now_et < datetime.datetime.combine(day, sess[0]):
        return "pre-open"
    if now_et < before:
        return "forming"
    if now_et < cutoff:
        return "watching"
    if now_et < datetime.datetime.combine(day, sess[1]):
        return "cutoff"
    return "after-close"


def write_watch(root, doc):
    os.makedirs(root, exist_ok=True)
    tmp = os.path.join(root, "watch.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    os.replace(tmp, os.path.join(root, "watch.json"))


_CODE = None


def code_fingerprint():
    """Short hash of the files that decide a trade, so every journal row says which code produced it."""
    global _CODE
    if _CODE is None:
        h = hashlib.sha256()
        files = glob.glob(os.path.join(HERE, "*.py")) + list(SKILL.values()) + [os.path.join(ROOT, "trader-entry", "entry.py")]
        for f in sorted(set(files)):
            if os.path.basename(f).startswith("test_"):
                continue
            h.update(os.path.relpath(f, ROOT).encode())
            with open(f, "rb") as fh:
                h.update(fh.read())
        _CODE = h.hexdigest()[:12]
    return _CODE


def provenance(cfg_path, symbols):
    try:
        with open(cfg_path, "rb") as fh:
            cfg = hashlib.sha256(fh.read()).hexdigest()[:12]
    except OSError:
        cfg = None
    return {"code": code_fingerprint(), "cfg": cfg, "symbols": list(symbols)}


def effective_config(cfg_path, root, equity):
    """The skills read dollars; the rule is percentages of the account's equity. Writes config.effective.json (the base
    config.json with budget and every dollar limit derived from `equity`) and returns its path."""
    cfg = _json(cfg_path)
    usd = lambda pct: round(equity * pct / 100, 2)
    cfg.update(budget=round(equity, 2), max_loss_per_trade_usd=usd(RISK_PCT), max_daily_loss_usd=usd(DAY_LOSS_PCT),
               max_position_pct=POSITION_PCT, max_order_usd=usd(ORDER_PCT), max_exposure_usd=usd(EXPOSURE_PCT))
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, "config.effective.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, path)
    return path


def held_usd(rows, day, positions, sent=()):
    """USD of shares held right now, valued at today's planned entries. `positions` is the broker's list; None (no
    broker, or it did not answer) counts every open row of today, which errs on the safe side. `sent` = symbols whose
    order went out in this pass and may not show as positions yet."""
    d = day.isoformat()
    today = {s: r for (dd, s), r in rows.items() if dd == d and r.get("status") == "open"}
    if positions is None:
        qty = {s: float(r.get("shares") or 0) for s, r in today.items()}
    else:
        qty = {x["symbol"]: abs(float(x.get("qty") or 0)) for x in positions}
        for s in sent:
            qty.setdefault(s, float((today.get(s) or {}).get("shares") or 0))
    return sum(q * float((today.get(s) or {}).get("entry") or 0) for s, q in qty.items())


def daily_block(rows, day, new, cfg_path, held=0.0):
    """The day limits across symbols (the risk skill sizes each order alone). -> reason, or '' when it fits."""
    try:
        lim = _json(cfg_path)
    except (OSError, ValueError):
        return ""
    add = float(new.get("shares") or 0) * float(new.get("entry") or 0)
    cap = lim.get("max_exposure_usd")          # only the effective config has it (no broker, no equity, no cap)
    if cap is not None and held + add > cap + 1e-9:
        return "exposure: %.0f USD held + %.0f new would pass the %.0f USD cap (%s %% of the capital)" % (held, add, cap, EXPOSURE_PCT)
    today = [r for (d, _), r in rows.items() if d == day.isoformat() and r.get("status") in ("open", "settled")]
    cap = lim.get("max_trades_per_day")
    if cap is not None and len(today) >= cap:
        return "daily limit: %d trades already today (max %s)" % (len(today), cap)
    cap = lim.get("max_daily_loss_usd")
    risk = sum(float(r.get("max_loss") or 0) for r in today) + float(new.get("max_loss") or 0)
    if cap is not None and risk > cap + 1e-9:
        return "daily limit: risk %.2f would pass the %.2f day limit" % (risk, cap)
    return ""


def mirror(broker, day, sym, root, log, prev, fresh):
    """Send the paper order; when the trigger is stale only look the order up (it may exist already, e.g. a
    POST whose answer was lost). Never raises. -> the journal row's broker dict."""
    cid = B.cid_of(day.isoformat(), sym)
    out = {"cid": cid, "attempts": (prev or {}).get("attempts", 0) + 1}
    try:
        if fresh:
            order = _json(os.path.join(root, "days", day.isoformat(), sym, "orders.json"))["orders"][0]
            out.update(broker.submit(order, day.isoformat(), sym))
        else:
            found = broker.find(cid)
            out.update(B.summary(found, cid) if found else {"skipped": "late: the order never reached the broker"})
    except Exception as e:                  # the simulated row stands whatever the broker does
        log("%s broker %s: %s" % (sym, "submit" if fresh else "lookup", e))
        out["error"] = str(e)[:200]
    return out


def real_result(b, row, rec):
    """Broker facts -> the journal's real-trade fields (R and $ from the real fill, like the simulated ones)."""
    b = dict(b, **rec)
    fill, out, risk = rec.get("fill_price"), rec.get("exit_price"), None
    if fill is not None:
        b["slippage"] = round(fill - row["entry"], 4)
        risk = fill - row["stop"]
    if fill is not None and out is not None and risk and risk > 0:
        b["R"], b["pnl"] = round((out - fill) / risk, 2), round((out - fill) * (rec.get("fill_qty") or 0), 2)
    return b


def reconcile_row(broker, b, row, d, sym, log):
    """What really happened with a row's paper order. Marks reconcile_pending until the exit is known. -> broker dict."""
    b = dict(b)
    tries = b.get("reconcile_tries", 0) + 1
    try:
        oid = b.get("id")
        if not oid:
            found = broker.find(b["cid"])
            if not found:
                return dict(b, status="none", reconcile_pending=False)       # it never reached the broker
            b.update(B.summary(found, b["cid"]))
            oid = b["id"]
        rec = broker.reconcile(oid, sym, d)
    except Exception as e:
        log("%s broker reconcile: %s" % (sym, e))
        return dict(b, last_error=str(e)[:200], reconcile_pending=True, reconcile_tries=tries)
    b = real_result(b, row, rec)
    done = not rec.get("fill_qty") or rec.get("exit_price") is not None
    b.pop("last_error", None)
    b.update(reconcile_pending=not done, reconcile_tries=tries)
    return b


def flatten_due(rows, broker, now_et, now_utc, log):
    """Flat-by: cancel the bracket legs and close the position of every open mirrored row whose time has come.
    Needs the client id, not the broker's id: a lost answer must not leave a position behind. -> changed."""
    changed = False
    for key, row in sorted(rows.items()):
        b = row.get("broker") or {}
        if row["status"] != "open" or b.get("flattened_at") or not (b.get("id") or b.get("cid")) or b.get("skipped"):
            continue
        d, sym = key
        at = datetime.datetime.combine(datetime.date.fromisoformat(d), E.parse_hhmm(row["until"], "until"))
        if now_et < at:
            continue
        try:
            broker.flatten(sym)
            nb = {k: v for k, v in b.items() if k != "last_error"}
            nb["flattened_at"] = E.iso(now_utc)
        except Exception as e:
            log("%s broker flatten: %s" % (sym, e))
            nb = dict(b, last_error=str(e)[:200])
        rows[key] = dict(row, broker=nb)
        changed = True
    return changed


def sweep_due(broker, bk, now_et, now_utc, sess, day, log):
    """Safety net: shortly before the bell (and until 30 min after, and before the open) nothing may be left
    in the account. Whatever is there is closed and reported in bk["leftover"]."""
    if not (broker and sess):
        return
    open_at, close = datetime.datetime.combine(day, sess[0]), datetime.datetime.combine(day, sess[1])
    lead = datetime.timedelta(minutes=SWEEP_LEAD)
    if not (open_at - datetime.timedelta(minutes=30) <= now_et < open_at or close - lead <= now_et < close + datetime.timedelta(minutes=30)):
        return
    try:
        left = broker.positions()
        if left:
            n = broker.sweep()
            bk["leftover"] = {"at": E.iso(now_utc), "positions": left, "closed": n}
            log("sweep: %d position(s) were still open: %s" % (len(left), left))
    except Exception as e:
        bk["sweep_error"] = str(e)[:200]
        log("sweep failed: %s" % e)


def alerts_of(rows, bk, day):
    """What should wake someone up: plain sentences, empty when all is well."""
    out = []
    if bk and not bk.get("ok"):
        out.append("La cuenta de Alpaca no está lista (%s). No se envían órdenes nuevas." % bk.get("error"))
    if bk and bk.get("leftover"):
        out.append("Quedaron posiciones abiertas al cierre y el bot las cerró a la fuerza: %s." % ", ".join(str(p.get("symbol")) for p in bk["leftover"]["positions"]))
    if bk and bk.get("sweep_error"):
        out.append("No se pudo comprobar si quedaba algo abierto al final del día (%s)." % bk["sweep_error"])
    recent = (day - datetime.timedelta(days=2)).isoformat()
    for (d, sym), r in sorted(rows.items()):
        b = r.get("broker") or {}
        if d < recent:
            continue
        if r["status"] == "open" and b.get("error") and not b.get("id") and b.get("attempts", 0) >= SEND_TRIES:
            out.append("%s: la orden no llegó a Alpaca tras %d intentos (%s)." % (sym, b["attempts"], b["error"]))
        if r["status"] == "open" and b.get("last_error"):
            out.append("%s: no se pudo cerrar la posición a la hora de salida (%s)." % (sym, b["last_error"]))
        if r["status"] == "settled" and b.get("reconcile_pending") and b.get("reconcile_tries", 0) >= RECONCILE_TRIES:
            out.append("%s %s: no se pudo leer el resultado real en Alpaca." % (d, sym))
    return out


def tick(now_et, symbols, cfg_path, root, offline=None, log=print, broker=None):
    cfg = E.read_config(cfg_path)
    now_utc = E.eastern_to_utc(now_et)
    day = now_et.date()
    today = day.isoformat()
    rows = read_journal(root)
    stray = [k for k, v in rows.items() if v["symbol"] not in symbols and v["status"] == "no_trade"] if symbols else []
    for k in stray:                          # junk from an old symbols.txt parse
        del rows[k]
    changed = bool(stray)
    sess = E.session(day)
    today_real = E.to_eastern(E.utc_now()).date() if not offline else day
    seen = {}
    sent = set()
    before = cutoff = None
    bk, can_send = None, False
    if broker:
        bk = dict(broker.check(), mode="paper")
        if bk.get("fatal"):                  # an account answered and it is not a paper one: touch nothing
            log("broker disabled: %s" % bk["error"])
            broker = None
        else:
            can_send = bk["ok"]
            if not can_send:                 # transient or blocked: no new orders, but flatten/reconcile still run
                log("broker not ready this pass (no new orders): %s" % bk["error"])
    prov = provenance(cfg_path, symbols)
    size_cfg, no_capital = cfg_path, False
    if broker:                               # the capital is the account's equity: one number, every limit a percentage
        eq = bk.get("equity")
        if eq and eq > 0:
            size_cfg = effective_config(cfg_path, root, eq)
        else:
            no_capital = True                # sizing with the file's old 5 000 USD would be wrong: no new entries this pass
            log("no equity from the broker this pass: no new entries")

    if broker:
        changed |= flatten_due(rows, broker, now_et, now_utc, log)      # first: it is time critical and needs no Yahoo
        sweep_due(broker, bk, now_et, now_utc, sess, day, log)
    if broker and can_send:                  # an order whose answer was lost is retried (idempotent) or adopted
        for key, row in sorted(rows.items()):
            b = row.get("broker") or {}
            if (row["status"] != "open" or not b.get("cid") or b.get("id") or b.get("skipped")
                    or b.get("attempts", 0) >= SEND_TRIES):
                continue
            d, sym = key
            rd = datetime.date.fromisoformat(d)
            late = (now_et - datetime.datetime.combine(rd, E.parse_hhmm(row["entry_time"], "entry"))).total_seconds() / 60
            rows[key] = dict(row, broker=mirror(broker, rd, sym, root, log, b, rd == day and late <= STALE_MIN))
            changed = True

    if sess:
        before = datetime.datetime.combine(day, E.parse_hhmm(cfg["no_entries_before"], "no_entries_before"))
        cutoff = E.early_cutoff(day, E.parse_hhmm(cfg["no_entries_after"], "no_entries_after"),
                                datetime.datetime.combine(day, sess[1]))
        for sym in ([] if no_capital else symbols):
            key = (today, sym)
            if key in rows or now_et < before:
                continue
            try:
                try:
                    chart = E.get_chart(sym, "5m", day, offline, today_real)
                    res = E.evaluate(chart, now_utc, cfg=cfg)
                    seen[sym] = {k: res.get(k) for k in ("status", "reason", "level", "last", "opening_range")}
                except E.EntryError as e:
                    log("%s: %s" % (sym, e))
                    res = None
                    seen[sym] = {"status": "no-data", "reason": str(e)}
                if res and res["status"] == "triggered":
                    row = chain(sym, day, res, size_cfg, cfg, now_utc, root, offline, chart=chart)
                    if size_cfg != cfg_path:
                        row["capital"] = _json(size_cfg)["budget"]       # the equity this decision was sized on
                    row["run"] = prov
                    if row["status"] == "open":
                        positions = None
                        if broker and can_send:
                            try:
                                positions = broker.positions()
                            except Exception as e:      # unknown: count the journal's open rows instead
                                log("positions unavailable (%s): exposure counted from the journal" % type(e).__name__)
                        why = daily_block(rows, day, row, size_cfg, held=held_usd(rows, day, positions, sent))
                        if why:
                            row.update(status="blocked", reason="risk: " + why)
                    if row["status"] == "open" and broker:
                        late = (now_et - datetime.datetime.combine(day, E.parse_hhmm(res["trigger"]["close_time"], "entry"))).total_seconds() / 60
                        if late > STALE_MIN:  # found after a restart or a Yahoo gap: a stale price must not become a market order
                            row["broker"] = {"skipped": "late trigger: found %d min after its bar closed, not mirrored" % late}
                        else:
                            row["broker"] = {"cid": B.cid_of(today, sym), "attempts": 0}
                            rows[key] = row
                            write_journal(root, rows)           # the row exists before the order does
                            if can_send:
                                row["broker"] = mirror(broker, day, sym, root, log, row["broker"], True)
                                sent.add(sym)
                            else:
                                row["broker"]["error"] = "broker not ready: %s" % bk["error"]
                    rows[key] = row
                    changed = True
                elif res and res["status"] == "expired":
                    rows[key] = {"date": today, "symbol": sym, "status": "no_trade", "reason": res["reason"],
                                 "decided_at": E.iso(now_utc)}
                    changed = True
                elif now_et >= datetime.datetime.combine(day, sess[1]) and not res:
                    rows[key] = {"date": today, "symbol": sym, "status": "no_trade", "reason": "no data from Yahoo",
                                 "decided_at": E.iso(now_utc)}
                    changed = True
            except Exception as e:           # one symbol must never stop the others
                log("%s: unexpected %s: %s" % (sym, type(e).__name__, e))
                seen[sym] = {"status": "error", "reason": "%s: %s" % (type(e).__name__, str(e)[:160])}

    settled_now = set()
    for (d, sym), row in sorted(rows.items()):
        if row["status"] != "open":
            continue
        rd = datetime.date.fromisoformat(d)
        close = E.session(rd)[1]
        if now_et < datetime.datetime.combine(rd, close) + datetime.timedelta(minutes=5):
            continue
        try:
            upd = settle(row, day_bars(E.get_chart(sym, "5m", rd, offline, today_real), rd))
        except E.EntryError as e:
            log("%s %s settle: %s" % (d, sym, e))
            upd = None
        except Exception as e:
            log("%s %s settle: unexpected %s: %s" % (d, sym, type(e).__name__, e))
            upd = None
        if upd is None and rd < day:
            upd = {"status": "settled", "outcome": "no_data", "R": None, "pnl": None}
        b = row.get("broker") or {}
        if upd and (b.get("id") or b.get("cid")) and not b.get("skipped"):
            if broker:
                upd["broker"] = reconcile_row(broker, b, row, d, sym, log)
            else:                            # switched off or refused: the real side is read when the broker is back
                upd["broker"] = dict(b, reconcile_pending=True)
        if upd:
            rows[(d, sym)] = dict(row, settled_at=E.iso(now_utc), **upd)
            settled_now.add((d, sym))
            changed = True
    if broker:                               # a reconcile that could not finish is retried every pass
        for key, row in sorted(rows.items()):
            b = row.get("broker") or {}
            if (key not in settled_now and row["status"] == "settled" and b.get("reconcile_pending")
                    and b.get("reconcile_tries", 0) < RECONCILE_TRIES):
                rows[key] = dict(row, broker=reconcile_row(broker, b, row, key[0], key[1], log))
                changed = True
    if changed:
        write_journal(root, rows)
    for sym in symbols:                      # every watched symbol shows up, also the ones with a trade today
        if (today, sym) in rows:             # the journal row wins over this pass's raw "triggered"
            r = rows[(today, sym)]
            seen[sym] = {"status": r["status"], "reason": r.get("reason") or ""}
    ok, why = E.trading_day(day)
    write_watch(root, {
        "at": E.iso(now_utc), "et": now_et.strftime("%Y-%m-%d %H:%M"), "date": today, "code": prov["code"],
        "phase": phase_of(now_et, sess, before, cutoff), "closed_reason": "" if ok else why,
        "next_open": None if sess and now_et < datetime.datetime.combine(day, sess[0]) else E.next_open(day),
        "opens": E.hm(sess[0]) if sess else None, "closes": E.hm(sess[1]) if sess else None,
        "entries_from": E.hm(before.time()) if before else None, "entries_until": E.hm(cutoff.time()) if cutoff else None,
        "broker": bk, "alerts": alerts_of(rows, bk, day), "symbols": seen})
    return rows


def shadow(cl, symbols, now_et, root, cfg_path, log=print):
    """Alpaca data next to Yahoo, for comparison only: nothing here can change a decision or a journal row."""
    day = now_et.date()
    sess = E.session(day)
    if not sess:
        return
    opn = datetime.datetime.combine(day, sess[0])
    if opn <= now_et < datetime.datetime.combine(day, sess[1]) + datetime.timedelta(minutes=MD.EOD_AFTER_MIN):
        MD.live(cl, E, symbols, day.isoformat(), E.ts_of(E.eastern_to_utc(opn)), log)
    if MD.eod_due(root, now_et, sess, E):
        MD.eod(cl, E, symbols, day, E.read_config(cfg_path), root, log)


def heartbeat(root, ticks, err, errors=0):
    os.makedirs(root, exist_ok=True)
    tmp = os.path.join(root, "heartbeat.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"at": E.iso(E.utc_now()), "ticks": ticks, "last_error": err, "errors": errors}, fh)
    os.replace(tmp, os.path.join(root, "heartbeat.json"))


def ping(url, fail, log=print):
    """healthchecks.io dead man's switch: a ping every pass, /fail when something needs a human."""
    if not url:
        return
    try:
        urllib.request.urlopen(url.rstrip("/") + ("/fail" if fail else ""), timeout=10).read()
    except Exception as e:
        log("healthchecks ping failed: %s" % e)


POLL = 60
SLIP = 0.30                 # USD a share: the measured entry slippage (27 c in 12 trades) plus a cent or two
# The capital is the account's equity, read from the broker every pass; every limit is a percentage of it. They live in the
# code, not in config.json (the volume copy never updates). At 100 000 USD they are the old 50 / 250 / 3 750 / 4 000 USD.
RISK_PCT = 0.05             # max loss per trade
DAY_LOSS_PCT = 0.25         # max loss per day
POSITION_PCT = 3.75         # one position
ORDER_PCT = 4.0             # one order
EXPOSURE_PCT = 10.0         # held at once across symbols


def pause(t0, period=POLL, now=time.monotonic, sleep=time.sleep):
    """Sleep until `period` seconds after the pass STARTED (not after it ended), so the cadence is 60 s, not 60 s plus the pass."""
    left = period - (now() - t0)
    if left > 0:
        sleep(left)
    return max(left, 0.0)


def daemon(args):
    ticks, err, errors = 0, None, 0
    broker = B.from_env()
    hc = os.environ.get("HC_PING_URL")
    dc = MD.client()
    if dc:                                  # Yahoo keeps deciding; this only notes when it showed each bar
        MD.wrap_yahoo(E, lambda: E.to_eastern(E.utc_now()).date().isoformat())
    print("paper broker: %s | healthchecks: %s | data shadow: %s | code %s" % (
        "ON (Alpaca paper)" if broker else "off (simulated only)", "on" if hc else "off", "on" if dc else "off",
        code_fingerprint()), flush=True)
    while True:
        t0 = time.monotonic()
        alerts = []
        try:
            now_et = E.to_eastern(E.utc_now())
            rows = tick(now_et, read_symbols(args.symbols), args.config, args.home, log=print, broker=broker)
            err = None
            with open(os.path.join(args.home, "watch.json"), encoding="utf-8") as fh:
                alerts = json.load(fh).get("alerts") or []
            try:                            # telegram must never be able to fail a pass
                N.after_tick(rows, alerts, now_et, E.utc_now(), E.session(now_et.date()), args.home, log=print)
            except Exception as e:
                print("notify failed: %s" % type(e).__name__, flush=True)
            if dc:                          # the data comparison must never be able to fail a pass either
                try:
                    shadow(dc, read_symbols(args.symbols), now_et, args.home, args.config, log=print)
                except Exception as e:
                    print("shadow failed: %s: %s" % (type(e).__name__, str(e)[:100]), flush=True)
        except Exception as e:          # the loop must outlive any one bad pass
            err = "%s: %s" % (type(e).__name__, e)
            print("tick failed:", err, flush=True)
        ticks += 1
        errors = errors + 1 if err else 0
        heartbeat(args.home, ticks, err, errors)
        for a in alerts:
            print("ALERT:", a, flush=True)
        ping(hc, bool(err or alerts))
        pause(t0)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=("tick", "daemon"))
    ap.add_argument("--symbols", help="file of tickers (default forward/symbols.txt)")
    ap.add_argument("--config", default=os.path.join(home(), "config.json"))
    ap.add_argument("--home", default=home())
    ap.add_argument("--now", help='New York time, e.g. "2026-10-19 10:16" (tick only)')
    ap.add_argument("--offline", help="folder with <SYM>.json (entry) and <SYM>-60d5m.json.gz (time machine)")
    a = ap.parse_args(argv)
    if a.mode == "daemon":
        daemon(a)
        return 0
    now = E.to_eastern(E.parse_now(a.now)) if a.now else E.to_eastern(E.utc_now())
    rows = tick(now, read_symbols(a.symbols), a.config, a.home, a.offline, broker=B.from_env())
    for (d, s), r in sorted(rows.items()):
        print(d, s, r["status"], r.get("reason") or "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
