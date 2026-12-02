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
SKIP = {"late trigger": "se detectó tarde y el precio ya no era fiable", "late": "la orden nunca llegó al broker"}
WHY = {"target": "llegó al objetivo de ganancia \U0001F3AF", "stop": "saltó el límite de pérdida \U0001F6D1",
       "close": "se cerró al final del día \U0001F514"}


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


def _won(r):
    b = r.get("broker") or {}
    return b.get("pnl") if b.get("pnl") is not None else r.get("pnl")


def _trade(sym, r, why_key="exit_reason"):
    """One short block per trade: who won or lost, simulated vs Alpaca in dollars, how it ended."""
    b = r.get("broker") or {}
    w = _won(r)
    word = "sin resultado todavía" if w is None else "ganó" if w > 0 else "perdió" if w < 0 else "quedó en tablas"
    out = ["%s <b>%s</b>: %s" % (_dot(w), html.escape(sym), word)]
    if b.get("skipped"):
        out.append("     \u26A0\uFE0F No se envió a Alpaca: %s" % SKIP.get(str(b["skipped"]).split(":")[0], html.escape(str(b["skipped"]).split(":")[0])))
        out.append("     En la simulación: %s" % _usd(r.get("pnl")))
        return "\n".join(out)
    if b.get("fill_price") is not None:
        out.append("     Simulación: %s \u00B7 Alpaca: %s" % (_usd(r.get("pnl")), _usd(b.get("pnl"))))
        out.append("     Cómo acabó: %s" % WHY.get(b.get("exit_reason"), "se cerró"))
        sl = b.get("slippage")
        if sl and abs(sl) >= 0.05:
            out.append("     Compró %s $ %s por acción que en la simulación" % (_n(abs(sl), 2), "más caro" if sl > 0 else "más barato"))
    elif b.get("error"):
        out.append("     \u274C Alpaca no aceptó la orden: %s" % html.escape(str(b["error"])[:80]))
        out.append("     En la simulación: %s" % _usd(r.get("pnl")))
    elif b.get("cid"):
        out.append("     \u23F3 Esperando el resultado real de Alpaca")
        out.append("     En la simulación: %s" % _usd(r.get("pnl")))
    else:
        out.append("     En la simulación: %s (sin envío a Alpaca)" % _usd(r.get("pnl")))
    return "\n".join(out)


def _cov(cov, day):
    if not cov.get(day):
        return ""
    pc = 100.0 * cov[day] / max(1, cov.get("_expected_" + day, 395))
    return "\U0001F4E1 El bot estuvo vigilando el %s %% del horario de bolsa %s" % (_n(pc), "\u2705" if pc >= 99 else "\U0001F6D1" if pc < 90 else "\u26A0\uFE0F")


def close_text(rows, day, cov):
    tr = _trades(rows, day)
    blocked = sum(1 for (d, _), r in rows.items() if d == day and r.get("status") == "blocked")
    head = "\U0001F4CA <b>Resumen del día \u00B7 %s</b>" % _date(day)
    bl = " (%d descartada%s por el control de riesgo)" % (blocked, "s" * (blocked != 1)) if blocked else ""
    if not tr:
        return "%s\n\n\U0001F634 Hoy el bot no hizo ninguna operación%s." % (head, bl)
    real_rows = [r for _, r in tr if (r.get("broker") or {}).get("pnl") is not None]
    out = [head, "", "Hoy el bot hizo %d %s%s." % (len(tr), "operación" if len(tr) == 1 else "operaciones", bl), ""]
    for s, r in tr:
        out += [_trade(s, r), ""]
    out.append("\U0001F4B0 <b>Total del día</b>: simulación %s \u00B7 Alpaca %s" % (
        _usd(sum(r.get("pnl") or 0 for _, r in tr)), _usd(sum(r["broker"]["pnl"] for r in real_rows)) if real_rows else "n/d"))
    out.append("<i>Alpaca es una cuenta de práctica con dinero ficticio. La simulación es lo que el bot esperaba que pasara.</i>")
    if _cov(cov, day):
        out += ["", _cov(cov, day)]
    return "\n".join(out)


def _avg(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def shadow_text(doc):
    """Yahoo (what decides) against Alpaca (what we are testing as a better source), in plain words."""
    ok = {s: v for s, v in ((doc or {}).get("symbols") or {}).items() if "error" not in v}
    if not ok:
        return ""
    out = ["\U0001F50D <b>Comparación de datos</b> (¿se parecen Yahoo y Alpaca?)",
           "Hoy el bot decidió con Yahoo. Alpaca solo se descargó en paralelo para comparar, no influyó en nada."]
    for key, name in (("sip", "Alpaca con todas las bolsas (llega con 15 min de retraso)"),
                      ("iex", "Alpaca en tiempo real (solo una bolsa, ve menos operaciones)")):
        rs = [v[key] for v in ok.values() if key in v]
        if not rs:
            continue
        same = sum(1 for r in rs if r.get("same_entry"))
        px, rng, miss = _avg([r.get("close_mean") for r in rs]), _avg([r.get("or_high_diff") for r in rs]), _avg([r.get("missing") for r in rs])
        out += ["", "\u2022 <b>%s</b>" % name,
                "   Los precios difieren de media %s céntimos por vela" % ("n/d" if px is None else _n(px, 1)),
                "   El techo del rango de apertura difiere %s céntimos" % ("n/d" if rng is None else _n(rng, 1)),
                "   Velas que Yahoo tiene y Alpaca no: %s de media" % ("n/d" if miss is None else _n(miss, 1)),
                "   %s Con sus datos el bot habría hecho lo mismo en %d de %d valores" % (
                    "\u2705" if same == len(rs) else "\u26A0\uFE0F", same, len(rs))]
    lag = doc.get("lag") or {}
    if lag.get("yahoo") or lag.get("iex"):
        out += ["", "\u23F1\uFE0F Segundos que tarda en aparecer una vela ya cerrada: " + ", ".join(
            "%s %s" % (n, "n/d" if k not in lag else "%d s" % lag[k]["mean"]) for k, n in (("yahoo", "Yahoo"), ("iex", "Alpaca en tiempo real")))]
    fd = [v.get("full_days") for v in ok.values() if v.get("full_days")]
    if fd:
        out.append("\U0001F4C5 Días completos en los últimos ~60 que sirven al simulador: Yahoo %s, Alpaca %s (de media)" % (
            _n(_avg([f["yahoo"] for f in fd]), 0), _n(_avg([f["sip"] for f in fd]), 0)))
    return "\n".join(out)


def detail_text(rows, day, cov, shadow=None):
    done = [(k, r) for k, r in sorted(rows.items()) if r.get("status") == "settled"]
    sim = [r["pnl"] for _, r in done if r.get("pnl") is not None]
    pairs = [(r["pnl"], r["broker"]["pnl"], r.get("max_loss") or 50) for _, r in done
             if r.get("pnl") is not None and (r.get("broker") or {}).get("pnl") is not None]
    real_pnl = sum((r.get("broker") or {}).get("pnl") or 0 for _, r in done)
    sessions = len({d for (d, _), _ in done})
    out = ["\U0001F50E <b>Detalle de la sesión \u00B7 %s</b>" % _date(day), ""]
    for s, r in _trades(rows, day):
        p = (r.get("tm") or {}).get("p_target")
        t = _trade(s, r)
        if p is not None:
            t += "\n     \U0001F3B2 Antes de entrar, el simulador daba un %s %% de opciones de llegar al objetivo" % _n(100 * p, 0)
        out += [t, ""]
    if len(out) == 2:
        out += ["Sin operaciones.", ""]
    if _cov(cov, day):
        out += [_cov(cov, day), ""]
    out.append("\U0001F4C8 <b>Cómo va la prueba</b> (%d sesi%s con operaciones, %d operaciones cerradas)" % (
        sessions, "ón" if sessions == 1 else "ones", len(done)))
    out.append("\u2705 Operaciones ganadoras en la simulación: %d de %d" % (sum(1 for x in sim if x > 0), len(sim)))
    if pairs:
        gap = sum(abs(a - b) for a, b, _ in pairs) / len(pairs)
        lim = 0.15 * sum(m for *_, m in pairs) / len(pairs)
        out.append("%s Lo real se parece a lo simulado: diferencia media de %s $ por operación (objetivo: menos de %s $)" % (
            "\u2705" if gap < lim else "\u26A0\uFE0F", _n(gap, 0), _n(lim, 0)))
    else:
        out.append("\u26AA Aún no hay operaciones con resultado real para comparar")
    out.append("%s Ganancia o pérdida real acumulada en Alpaca: %s (si baja de \u2212250 $, la prueba se detiene)" % (
        "\U0001F6D1" if real_pnl <= -250 else _dot(real_pnl), _usd(real_pnl)))
    if shadow_text(shadow):
        out += ["", shadow_text(shadow)]
    out += ["", "\U0001F9EA Con tan pocas operaciones no se puede saber si el método gana dinero. Esta prueba sirve para comprobar que todo funciona y que lo real se parece a lo simulado."]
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
    if new and send("\U0001F6A8 <b>Aviso del bot de trading</b>\n\n" + "\n".join("\u2022 " + html.escape(a) for a in new)
                              + "\n\n\U0001F4A1 Más información en el panel: dawsontradingbot.apps.dawsonwebs.com", log):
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
        if past and "detail:" + past[-1] not in st["sent"] and send(detail_text(rows, past[-1], cov, _load(root, "shadow/%s.json" % past[-1])), log):
            st["sent"].append("detail:" + past[-1])
            changed = True
    if changed:
        _save(root, "notified.json", st)
