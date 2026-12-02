"""Telegram from the runner: instant alerts, a short summary after the close, the detail next morning.

Needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in the environment; without them every function is a no-op.
Deterministic text, no LLM. State lives in the volume (notified.json, coverage.json), so a restart never repeats
a message, and the first run does not backfill history. Never logs the URL: it holds the token.
"""
import datetime
import html
import json
import os
import re
import urllib.parse
import urllib.request

SETTLE_GRACE_MIN = 90        # send the close summary anyway this long after the bell, even if a reconcile is pending


def send(text, log=print):
    """HTML-formatted; if Telegram rejects the markup the same text goes out plain."""
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (tok and chat):
        return False
    url = "https://api.telegram.org/bot%s/sendMessage" % tok
    for mode, body in (("HTML", text), (None, re.sub(r"</?[a-z]+>", "", html.unescape(text)))):
        try:
            data = {"chat_id": chat, "text": body[:4000]}
            if mode:
                data["parse_mode"] = mode
            urllib.request.urlopen(url, urllib.parse.urlencode(data).encode(), timeout=10).read()
            return True
        except Exception as e:
            log("telegram failed (%s): %s" % (mode or "plain", type(e).__name__))     # never the URL: it holds the token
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


DAYS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
SKIP = {"late trigger": "disparo tardío, ya no es fiable", "late": "la orden nunca llegó al broker"}
WHY = {"target": "\U0001F3AF objetivo", "stop": "\U0001F6D1 stop", "close": "\U0001F514 cierre"}


def _n(x, d=1):
    return ("%.*f" % (d, x)).replace(".", ",")


def _r(x):
    return "n/d" if x is None else ("%+.1fR" % x).replace(".", ",")


def _usd(x):
    return "n/d" if x is None else "%+.0f $" % x


def _date(d):
    dt = datetime.date.fromisoformat(d)
    return "%s %d %s" % (DAYS[dt.weekday()], dt.day, MONTHS[dt.month - 1])


def _dot(x):
    return "\u26AA" if x is None else ("\U0001F7E2" if x > 0 else "\U0001F534")


def _trades(rows, day):
    return [(s, r) for (d, s), r in sorted(rows.items()) if d == day and r.get("status") in ("open", "settled")]


def _pending(r):
    b = r.get("broker") or {}
    return bool(b.get("reconcile_pending")) or (b.get("cid") and not b.get("id") and not b.get("skipped") and not b.get("status"))


def _trade(sym, r, extra=""):
    """Two lines per trade: the simulated result, then what Alpaca did."""
    b = r.get("broker") or {}
    top = "%s <b>%s</b>  sim %s (%s)%s" % (_dot(b.get("R", r.get("R"))), html.escape(sym), _r(r.get("R")), _usd(r.get("pnl")), extra)
    if b.get("skipped"):
        low = "\u21B3 \u26A0\uFE0F no enviada a Alpaca: %s" % SKIP.get(str(b["skipped"]).split(":")[0], html.escape(str(b["skipped"]).split(":")[0]))
    elif b.get("fill_price") is not None:
        low = "\u21B3 Alpaca %s (%s) \u00B7 deslizamiento %s \u00B7 %s" % (
            _r(b.get("R")), _usd(b.get("pnl")), _n(b.get("slippage") or 0, 2), WHY.get(b.get("exit_reason"), "salida ?"))
    elif b.get("error"):
        low = "\u21B3 \u274C Alpaca: error (%s)" % html.escape(str(b["error"])[:60])
    elif b.get("cid"):
        low = "\u21B3 \u23F3 Alpaca: pendiente de leer el fill"
    else:
        return top
    return top + "\n     " + low


def _cov(cov, day):
    if not cov.get(day):
        return ""
    pc = 100.0 * cov[day] / max(1, cov.get("_expected_" + day, 395))
    return "\U0001F4E1 Vigía activo el %s %% de la sesión %s" % (_n(pc), "\u2705" if pc >= 99 else "\U0001F6D1" if pc < 90 else "\u26A0\uFE0F")


def close_text(rows, day, cov):
    tr = _trades(rows, day)
    blocked = sum(1 for (d, _), r in rows.items() if d == day and r.get("status") == "blocked")
    head = "\U0001F4CA <b>Cierre \u00B7 %s</b>" % _date(day)
    if not tr:
        return "%s\n\n\U0001F634 Sin operaciones hoy%s." % (head, " (%d bloqueada%s por riesgo)" % (blocked, "s" * (blocked != 1)) if blocked else "")
    real_rows = [r for _, r in tr if (r.get("broker") or {}).get("pnl") is not None]
    out = [head, "", "\U0001F539 %d operaci%s%s" % (len(tr), "ón" if len(tr) == 1 else "ones", " \u00B7 \U0001F6AB %d bloqueada%s" % (blocked, "s" * (blocked != 1)) if blocked else ""), ""]
    out += [_trade(s, r) for s, r in tr]
    out += ["", "\U0001F4B0 Simulado <b>%s</b> \u00B7 Alpaca paper <b>%s</b> (%d con fill real)" % (
        _usd(sum(r.get("pnl") or 0 for _, r in tr)), _usd(sum(r["broker"]["pnl"] for r in real_rows)), len(real_rows))]
    if _cov(cov, day):
        out.append(_cov(cov, day))
    return "\n".join(out)


def detail_text(rows, day, cov):
    done = [(k, r) for k, r in sorted(rows.items()) if r.get("status") == "settled"]
    sim = [r["R"] for _, r in done if r.get("R") is not None]
    gaps = [abs(r["R"] - r["broker"]["R"]) for _, r in done if r.get("R") is not None and (r.get("broker") or {}).get("R") is not None]
    real_pnl = sum((r.get("broker") or {}).get("pnl") or 0 for _, r in done)
    sessions = len({d for (d, _), _ in done})
    out = ["\U0001F50E <b>Detalle \u00B7 %s</b>" % _date(day), ""]
    for s, r in _trades(rows, day):
        p = (r.get("tm") or {}).get("p_target")
        out.append(_trade(s, r, "\n     \U0001F3B2 el simulador daba %s %% de llegar al objetivo \u2192 %s" % (
            _n(100 * p, 0) if p is not None else "n/d", WHY.get(r.get("outcome"), html.escape(str(r.get("outcome") or r.get("status")))))))
    if len(out) == 2:
        out.append("Sin operaciones.")
    gap = sum(gaps) / len(gaps) if gaps else None
    if _cov(cov, day):
        out += ["", _cov(cov, day)]
    out += ["", "\U0001F4C8 <b>Acumulado</b> \u00B7 %d sesi%s, %d operaciones cerradas" % (sessions, "ón" if sessions == 1 else "ones", len(done)),
            "\u2705 Aciertos simulados %d/%d \u00B7 R medio %s" % (sum(1 for x in sim if x > 0), len(sim), _r(sum(sim) / len(sim)) if sim else "n/d"),
            "%s Diferencia sim\u2013real %s (criterio &lt; 0,15R, %d pares)" % ("\u2705" if gap is not None and gap < 0.15 else "\u26A0\uFE0F" if gap is not None else "\u26AA", "n/d" if gap is None else _n(gap, 2) + "R", len(gaps)),
            "%s P&amp;L real %s (parada en \u2212250 $)" % ("\U0001F6D1" if real_pnl <= -250 else _dot(real_pnl), _usd(real_pnl))]
    out += ["", "\U0001F9EA Muestra pequeña: valida el sistema, no demuestra ventaja."]
    return "\n".join(out)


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
    if new and send("\U0001F6A8 <b>Alerta \u00B7 dawsontradingbot</b>\n\n" + "\n".join("\u2022 " + html.escape(a) for a in new)
                              + "\n\n\U0001F4A1 Detalle en el panel: dawsontradingbot.apps.dawsonwebs.com", log):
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
