#!/usr/bin/env python3
"""Daily scoreboard of the forward test against docs/criterio-test.md. Read-only: one GET, nothing written or sent.

    PANEL_PASSWORD=... python3 tools/marcador.py https://HOST      # reads HOST/api/state, Basic auth (PANEL_USER, default ivan)
    python3 tools/marcador.py state.json                           # an /api/state saved earlier

The journal is split by `row.run.code`: the criterion asks for ONE code hash over the 10 sessions, so a change shows up as
a new block, not as a blended number. Tick coverage and the closing sweep are not in the journal: read them in Telegram.
Standard library only.
"""
import base64
import datetime
import json
import os
import sys
import urllib.request

START = datetime.date(2026, 12, 2)      # session 1 of 10 (docs/criterio-test.md)
SESSIONS = 10
STOP_LOSS_USD = -250.0                  # immediate stop: real cumulative paper loss of 250 USD
MAX_ERR_R = 0.15                        # criterion 2
MAX_CAL_PP = 15.0                       # criterion 3


def load(src, user=None, pw=None):
    if src.startswith("http"):
        req = urllib.request.Request(src.rstrip("/") + "/api/state")
        if pw:
            req.add_header("Authorization", "Basic " + base64.b64encode(("%s:%s" % (user, pw)).encode()).decode())
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    with open(src, encoding="utf-8") as fh:
        return json.load(fh)


def sessions_done(server_time):
    """Weekdays from START through the last session that has closed. ponytail: fixed EST (UTC-5), no holiday calendar;
    right for 2-15 Dec 2026, revisit if the test runs past 24 Dec or into DST."""
    et = datetime.datetime.fromtimestamp(server_time, datetime.timezone.utc) - datetime.timedelta(hours=5)
    last = et.date() if et.time() >= datetime.time(16, 5) else et.date() - datetime.timedelta(days=1)
    n, d = 0, START
    while d <= last:
        n += d.weekday() < 5
        d += datetime.timedelta(days=1)
    return n


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def block(rows):
    """Numbers of one code hash. A row counts as a trade when the risk check passed it (status open or settled)."""
    trades = [r for r in rows if r.get("status") in ("open", "settled")]
    settled = [r for r in trades if r.get("status") == "settled" and r.get("R") is not None]
    real = sorted((r for r in trades if (r.get("broker") or {}).get("pnl") is not None),
                  key=lambda r: (r["date"], r.get("entry_at") or ""))
    both = [(r["R"], r["broker"]["R"]) for r in settled if (r.get("broker") or {}).get("R") is not None]
    cum = peak = dd = 0.0
    for r in real:
        cum += r["broker"]["pnl"]
        peak = max(peak, cum)
        dd = min(dd, cum - peak)
    pts = [r["tm"]["p_target"] for r in settled if (r.get("tm") or {}).get("p_target") is not None]
    hits = [1.0 if r.get("outcome") == "target" else 0.0 for r in settled if (r.get("tm") or {}).get("p_target") is not None]
    # a PASSed row whose order the broker never took (no id, or a skip/error) breaks criterion 1
    refused = [r for r in trades if not (r.get("broker") or {}).get("id") and not (r.get("broker") or {}).get("status")]
    return {"days": sorted({r["date"] for r in rows}), "trades": len(trades), "settled": len(settled),
            "sim_pnl": sum(r.get("pnl") or 0 for r in settled), "real_n": len(real), "real_pnl": cum, "real_dd": dd,
            "err_n": len(both), "err": mean([abs(a - b) for a, b in both]),
            "cal_n": len(pts), "p_pred": mean(pts), "p_obs": mean(hits), "refused": refused}


def pct(x):
    return "n/d" if x is None else "%.0f %%" % (100 * x)


def render(state):
    files = state["files"]
    rows = (files.get("journal") or {}).get("data") or []
    watch = (files.get("watch") or {}).get("data") or {}
    left = ((watch.get("broker") or {}).get("leftover") or {}).get("positions")
    n = sessions_done(state["server_time"])
    out = ["# Marcador del test (criterio: docs/criterio-test.md)", "",
           "Sesion %d de %d cerradas (cuentan desde %s). Si hoy esta en marcha, no cuenta hasta las 16:05 ET." % (min(n, SESSIONS), SESSIONS, START),
           "Posiciones olvidadas hoy en la cuenta: %s." % (", ".join(str(p.get("symbol")) for p in left) if left else "ninguna")]
    codes = {}
    for r in rows:
        codes.setdefault((r.get("run") or {}).get("code") or "sin codigo", []).append(r)
    if not codes:
        return "\n".join(out + ["", "El journal esta vacio."])
    total_real = 0.0
    for code, rs in sorted(codes.items(), key=lambda kv: min(r["date"] for r in kv[1])):
        b = block(rs)
        total_real += b["real_pnl"]
        err_ok = None if b["err"] is None else b["err"] < MAX_ERR_R
        cal_ok = None if b["p_pred"] is None else abs(b["p_pred"] - b["p_obs"]) * 100 <= MAX_CAL_PP
        flag = lambda ok: "n/d" if ok is None else ("cumple por ahora" if ok else "NO cumple por ahora")
        out += ["", "## Codigo %s: %s a %s (%d dias con filas)" % (code, b["days"][0], b["days"][-1], len(b["days"])),
                "- Operaciones: %d (%d liquidadas en el simulador, %d con resultado real)" % (b["trades"], b["settled"], b["real_n"]),
                "- Dinero: simulado %+.2f USD, real %+.2f USD (antes de comisiones), peor caida real %.2f USD" % (b["sim_pnl"], b["real_pnl"], b["real_dd"]),
                "- Criterio 1, ordenes aceptadas: %s" % ("TODAS" if not b["refused"] else "FALTAN: " + ", ".join("%s %s" % (r["date"], r["symbol"]) for r in b["refused"])),
                "- Criterio 2, error medio |R sim - R real| (limite %.2f R): %s sobre %d operaciones, %s" % (MAX_ERR_R, "n/d" if b["err"] is None else "%.2f R" % b["err"], b["err_n"], flag(err_ok)),
                "- Criterio 3, p(objetivo) predicha %s contra observada %s (margen %d puntos) sobre %d: %s" % (pct(b["p_pred"]), pct(b["p_obs"]), MAX_CAL_PP, b["cal_n"], flag(cal_ok))]
        if b["err_n"] < 10 or b["cal_n"] < 10:
            out.append("- Aviso: menos de 10 operaciones en estas medias; es ruido, no un veredicto.")
    out += ["", "## Paradas inmediatas",
            "- Perdida real acumulada de 250 USD: acumulado real %+.2f USD (%s)" % (total_real, "PARAR" if total_real <= STOP_LOSS_USD else "lejos"),
            "- Posicion pasada la noche y cobertura < 90 %: no se ven aqui; mirar el Telegram de la manana."]
    return "\n".join(out)


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    print(render(load(argv[1], os.environ.get("PANEL_USER", "ivan"), os.environ.get("PANEL_PASSWORD"))))


if __name__ == "__main__":
    main(sys.argv)
