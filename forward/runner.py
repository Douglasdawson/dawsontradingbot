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
import importlib.util
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import broker as B  # noqa: E402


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
    rows = {}
    try:
        with open(journal_path(root), encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    r = json.loads(line)
                    rows[(r["date"], r["symbol"])] = r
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
    p = subprocess.run([sys.executable, SKILL[script]] + [str(a) for a in args],
                       capture_output=True, text=True, cwd=ROOT, timeout=300)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def until_for(day, flat_by):
    """The replay/settle end: the flat-by time, or the early close. -> ('HH:MM', last_slot)."""
    close = E.session(day)[1]
    close_min = close.hour * 60 + close.minute
    h, m = (int(x) for x in flat_by.split(":"))
    end = min(h * 60 + m, close_min)
    return "%02d:%02d" % divmod(end, 60), (end - OPEN_MIN) // 5 - 1


def chain(sym, day, res, cfg_path, cfg, now_utc, root, offline):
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
    rc, out = _run("exit", "plan", "--from", p("entry.json"), "--config", cfg_path, "--now", at,
                   "--write", p("plan.json"), "--json")
    if rc:
        return dict(row, reason="exit plan: " + out.strip().splitlines()[-1][:200])
    plan = _json(p("plan.json"))
    row.update(stop=plan["stop"], target=plan["target"], risk_per_share=plan["risk_per_share"])
    tm_args = ["run", "--plan", p("plan.json"), "--now", at, "--until", until, "--write", p("tm.json"), "--json"]
    if offline:
        tm_args += ["--offline", offline]
    rc, out = _run("tm", *tm_args)
    if rc:
        row["reason"] = "time machine: " + out.strip().splitlines()[-1][:200]
    else:
        tm = _json(p("tm.json"))
        mc, h = tm["mc"], tm["history"]
        row["tm"] = {k: mc.get(k) for k in ("p_target", "p_stop", "p_neither", "p_green", "avg_R",
                                            "replays", "seed", "pool_sessions", "until")}
        row["hist"] = {k: h.get(k) for k in ("sessions", "triggered", "target", "stop", "close", "avg_R")}
    rc, out = _run("size", "--plan", p("plan.json"), "--config", cfg_path, "--now", at,
                   "--write", p("orders.json"), "--json")
    if rc:
        return dict(row, reason="size: " + out.strip().splitlines()[-1][:200])
    order = _json(p("orders.json"))["orders"][0]
    row["shares"] = int(float(order.get("qty") or 0))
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


def send(broker, day, sym, root, log):
    """Mirror a PASSed order to the paper broker. Never raises: the simulated row stands either way."""
    try:
        order = _json(os.path.join(root, "days", day.isoformat(), sym, "orders.json"))["orders"][0]
        return broker.submit(order, day.isoformat(), sym)
    except (B.BrokerError, OSError, ValueError, KeyError, IndexError) as e:
        log("%s broker submit: %s" % (sym, e))
        return {"error": str(e)[:200]}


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


def tick(now_et, symbols, cfg_path, root, offline=None, log=print, broker=None):
    cfg = E.read_config(cfg_path)
    now_utc = E.eastern_to_utc(now_et)
    day = now_et.date()
    rows = read_journal(root)
    stray = [k for k, v in rows.items() if v["symbol"] not in symbols and v["status"] == "no_trade"]  # junk from an old symbols.txt parse
    for k in stray:
        del rows[k]
    changed = bool(stray)
    sess = E.session(day)
    today_real = E.to_eastern(E.utc_now()).date() if not offline else day
    seen = {}
    before = cutoff = None
    bk = None
    if broker:
        bk = dict(broker.check(), mode="paper")
        if not bk["ok"]:
            log("broker disabled this pass: %s" % bk["error"])
            broker = None

    if sess:
        before = datetime.datetime.combine(day, E.parse_hhmm(cfg["no_entries_before"], "no_entries_before"))
        cutoff = E.early_cutoff(day, E.parse_hhmm(cfg["no_entries_after"], "no_entries_after"),
                                datetime.datetime.combine(day, sess[1]))
        for sym in symbols:
            if (day.isoformat(), sym) in rows or now_et < before:
                continue
            try:
                chart = E.get_chart(sym, "5m", day, offline, today_real)
                res = E.evaluate(chart, now_utc, cfg=cfg)
                seen[sym] = {k: res.get(k) for k in ("status", "reason", "level", "last", "opening_range")}
            except E.EntryError as e:
                log("%s: %s" % (sym, e))
                res = None
                seen[sym] = {"status": "no-data", "reason": str(e)}
            if res and res["status"] == "triggered":
                row = chain(sym, day, res, cfg_path, cfg, now_utc, root, offline)
                if broker and row["status"] == "open":
                    row["broker"] = send(broker, day, sym, root, log)
                rows[(day.isoformat(), sym)] = row
                changed = True
            elif res and res["status"] == "expired":
                rows[(day.isoformat(), sym)] = {"date": day.isoformat(), "symbol": sym, "status": "no_trade",
                                                "reason": res["reason"], "decided_at": E.iso(now_utc)}
                changed = True
            elif now_et >= datetime.datetime.combine(day, sess[1]) and not res:
                rows[(day.isoformat(), sym)] = {"date": day.isoformat(), "symbol": sym, "status": "no_trade",
                                                "reason": "no data from Yahoo", "decided_at": E.iso(now_utc)}
                changed = True

    for (d, sym), row in sorted(rows.items()):
        b = row.get("broker") or {}
        if (broker and row["status"] == "open" and b.get("id") and not b.get("flattened_at") and d == day.isoformat()
                and now_et >= datetime.datetime.combine(day, E.parse_hhmm(row["until"], "until"))):
            try:                                  # flat-by: cancel the bracket legs and close what is left
                broker.flatten(sym)
                rows[(d, sym)] = row = dict(row, broker=dict(b, flattened_at=E.iso(now_utc)))
            except B.BrokerError as e:
                log("%s broker flatten: %s" % (sym, e))
                rows[(d, sym)] = row = dict(row, broker=dict(b, last_error=str(e)[:200]))
            changed = True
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
        if upd is None and rd < day:
            upd = {"status": "settled", "outcome": "no_data", "R": None, "pnl": None}
        b = row.get("broker") or {}
        if upd and broker and b.get("id"):
            try:
                upd["broker"] = real_result(b, row, broker.reconcile(b["id"], sym, d))
            except B.BrokerError as e:
                log("%s broker reconcile: %s" % (sym, e))
                upd["broker"] = dict(b, last_error=str(e)[:200])
        if upd:
            rows[(d, sym)] = dict(row, settled_at=E.iso(now_utc), **upd)
            changed = True
    if changed:
        write_journal(root, rows)
    ok, why = E.trading_day(day)
    write_watch(root, {
        "at": E.iso(now_utc), "et": now_et.strftime("%Y-%m-%d %H:%M"), "date": day.isoformat(),
        "phase": phase_of(now_et, sess, before, cutoff), "closed_reason": "" if ok else why,
        "next_open": None if sess and now_et < datetime.datetime.combine(day, sess[0]) else E.next_open(day),
        "opens": E.hm(sess[0]) if sess else None, "closes": E.hm(sess[1]) if sess else None,
        "entries_from": E.hm(before.time()) if before else None, "entries_until": E.hm(cutoff.time()) if cutoff else None,
        "broker": bk, "symbols": seen})
    return rows


def heartbeat(root, ticks, err):
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, "heartbeat.json"), "w", encoding="utf-8") as fh:
        json.dump({"at": E.iso(E.utc_now()), "ticks": ticks, "last_error": err}, fh)


def daemon(args):
    ticks, err = 0, None
    broker = B.from_env()
    print("paper broker: %s" % ("ON (Alpaca paper)" if broker else "off (simulated only)"), flush=True)
    while True:
        try:
            tick(E.to_eastern(E.utc_now()), read_symbols(args.symbols), args.config, args.home, log=print, broker=broker)
            err = None
        except Exception as e:          # the loop must outlive any one bad pass
            err = "%s: %s" % (type(e).__name__, e)
            print("tick failed:", err, flush=True)
        ticks += 1
        heartbeat(args.home, ticks, err)
        time.sleep(60)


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
