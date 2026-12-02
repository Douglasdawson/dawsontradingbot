"""Telegram from the runner: instant alerts, a short summary after the close, the detail next morning.

Needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in the environment; without them every function is a no-op.
Deterministic text, no LLM. State lives in the volume (notified.json, coverage.json), so a restart never repeats
a message, and the first run does not backfill history. Never logs the URL: it holds the token.
"""
import datetime
import json
import os
import urllib.parse
import urllib.request

SETTLE_GRACE_MIN = 90        # send the close summary anyway this long after the bell, even if a reconcile is pending


def send(text, log=print):
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (tok and chat):
        return False
    try:
        body = urllib.parse.urlencode({"chat_id": chat, "text": text[:4000]}).encode()
        urllib.request.urlopen("https://api.telegram.org/bot%s/sendMessage" % tok, body, timeout=10).read()
        return True
    except Exception as e:
        log("telegram failed: %s" % type(e).__name__)
        return False


def _load(root, name):
    try:
        with open(os.path.join(root, name), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _save(root, name, doc):
    tmp = os.path.join(root, name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    os.replace(tmp, os.path.join(root, name))


def count_tick(root, now_et, sess):
    """One successful pass inside 09:30 to close+5 min counts as one minute of coverage (the criterion's >= 99 %)."""
    if not sess:
        return
    open_at = datetime.datetime.combine(now_et.date(), sess[0])
    end = datetime.datetime.combine(now_et.date(), sess[1]) + datetime.timedelta(minutes=5)
    if not open_at <= now_et < end:
        return
    cov = _load(root, "coverage.json") or {}
    day = now_et.date().isoformat()
    cov[day] = cov.get(day, 0) + 1
    cov["_expected_" + day] = int((end - open_at).total_seconds() // 60)
    _save(root, "coverage.json", cov)


def _r(x):
    return "n/d" if x is None else "%+.2fR" % x


def _usd(x):
    return "n/d" if x is None else "%+.0f $" % x


def _trades(rows, day):
    return [(s, r) for (d, s), r in sorted(rows.items()) if d == day and r.get("status") in ("open", "settled")]


def _pending(r):
    b = r.get("broker") or {}
    return bool(b.get("reconcile_pending")) or (b.get("cid") and not b.get("id") and not b.get("skipped") and not b.get("status"))


def _line(sym, r):
    b = r.get("broker") or {}
    real = ""
    if b.get("skipped"):
        real = " | real: no enviada (%s)" % str(b["skipped"]).split(":")[0]
    elif b.get("fill_price") is not None:
        real = " | real %s %s, desliz. %+.2f, salida %s" % (_r(b.get("R")), _usd(b.get("pnl")), b.get("slippage") or 0, b.get("exit_reason") or "?")
    elif b.get("error"):
        real = " | real: error (%s)" % str(b["error"])[:60]
    return "%s: sim %s %s%s" % (sym, _r(r.get("R")), _usd(r.get("pnl")), real)


def close_text(rows, day, cov):
    tr = _trades(rows, day)
    blocked = sum(1 for (d, _), r in rows.items() if d == day and r.get("status") == "blocked")
    if not tr:
        return "Cierre %s: sin operaciones (%d bloqueadas por riesgo)." % (day, blocked)
    sim = sum(r.get("pnl") or 0 for _, r in tr)
    real_rows = [r for _, r in tr if (r.get("broker") or {}).get("pnl") is not None]
    real = sum(r["broker"]["pnl"] for r in real_rows)
    c = ""
    if cov.get(day):
        c = "\nCobertura del vigia: %.1f %%" % (100.0 * cov[day] / max(1, cov.get("_expected_" + day, 395)))
    return "Cierre %s: %d operaciones, %d bloqueadas.\n%s\nSimulado %s | Alpaca paper %s (%d con fill real)%s" % (
        day, len(tr), blocked, "\n".join(_line(s, r) for s, r in tr), _usd(sim), _usd(real), len(real_rows), c)


def detail_text(rows, day, cov):
    done = [(k, r) for k, r in sorted(rows.items()) if r.get("status") == "settled"]
    sim = [r["R"] for _, r in done if r.get("R") is not None]
    gaps = [abs(r["R"] - r["broker"]["R"]) for _, r in done if r.get("R") is not None and (r.get("broker") or {}).get("R") is not None]
    real_pnl = sum((r.get("broker") or {}).get("pnl") or 0 for _, r in done)
    wins = sum(1 for x in sim if x > 0)
    sessions = len({d for (d, _), _ in done})
    tr = _trades(rows, day)
    lines = []
    for s, r in tr:
        tm = r.get("tm") or {}
        lines.append("%s p_target %s%% -> %s | %s" % (s, round(100 * tm["p_target"]) if tm.get("p_target") is not None else "n/d",
                                                        r.get("outcome") or r.get("status"), _line(s, r).split(": ", 1)[1]))
    return ("Detalle %s\n%s\n\nAcumulado (%d sesiones con operacion, %d operaciones cerradas):\n"
            "- aciertos simulados %d/%d, R medio simulado %s\n- diferencia media |R sim - R real| %s (criterio < 0.15R, %d pares)\n"
            "- P&L real acumulado %s (parada en -250 $)\n- muestra pequena: no demuestra ventaja, valida el sistema") % (
        day, "\n".join(lines) or "sin operaciones", sessions, len(done), wins, len(sim),
        _r(sum(sim) / len(sim)) if sim else "n/d", "%.2fR" % (sum(gaps) / len(gaps)) if gaps else "n/d", len(gaps), _usd(real_pnl))


def after_tick(rows, alerts, now_et, now_utc, sess, root, log=print, send=send):
    """Called after every successful pass. Sends at most what is new."""
    cov_changed = count_tick(root, now_et, sess)
    st = _load(root, "notified.json")
    if st is None:                           # first run: history is not replayed
        dates = {d for d, _ in rows}
        st = {"sent": ["%s:%s" % (k, d) for d in dates for k in ("close", "detail")], "alerts": {}}
        _save(root, "notified.json", st)
    today = now_et.date().isoformat()
    changed = False
    st["alerts"] = {today: st["alerts"].get(today, [])}
    new = [a for a in alerts if a not in st["alerts"][today]]
    if new and send("ALERTA dawsontradingbot\n" + "\n".join("- " + a for a in new), log):
        st["alerts"][today] += new
        changed = True
    cov = _load(root, "coverage.json") or {}
    if sess and "close:" + today not in st["sent"]:
        close = datetime.datetime.combine(now_et.date(), sess[1])
        if now_et >= close + datetime.timedelta(minutes=5):
            tr = _trades(rows, today)
            ready = all(r.get("status") == "settled" and not _pending(r) for _, r in tr)
            if (ready or now_et >= close + datetime.timedelta(minutes=SETTLE_GRACE_MIN)) and send(close_text(rows, today, cov), log):
                st["sent"].append("close:" + today)
                changed = True
    if now_utc.hour * 60 + now_utc.minute >= 355:      # after the 05:50 UTC briefing
        past = sorted({d for (d, _), r in rows.items() if d < today and r.get("status") in ("open", "settled")})
        if past and "detail:" + past[-1] not in st["sent"] and send(detail_text(rows, past[-1], cov), log):
            st["sent"].append("detail:" + past[-1])
            changed = True
    if changed:
        _save(root, "notified.json", st)
