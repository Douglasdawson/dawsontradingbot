#!/usr/bin/env python3
"""Daily scoreboard of the forward test against docs/criterio-test.md. Read-only: one GET, nothing written or sent.

    PANEL_PASSWORD=... python3 tools/marcador.py https://HOST      # reads HOST/api/state, Basic auth (PANEL_USER, default ivan)
    python3 tools/marcador.py state.json                           # an /api/state saved earlier

The journal is split by `row.run.code`: the criterion asks for ONE code hash over the 10 sessions, so a change shows up as
a new block, not as a blended number. Tick coverage comes from coverage.json (served in /api/state since the panel got the
Marcador tab). Positions held overnight are not persisted anywhere: read the Telegram of the morning.
`summary()` is the one source of these numbers: the CLI prints it and panel/panel.py serves it as `marcador`.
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
MIN_COVERAGE = 99.0                     # criterion 1: tick coverage between 09:30 and 16:05 ET
STOP_COVERAGE = 90.0                    # immediate stop: coverage below this in any session
SMALL_N = 10                            # fewer trades than this in an average is noise, not a verdict
EXPECTED_MIN = 395                      # minutes in a full session (notify.py default when coverage.json lacks the key)


def load(src, user=None, pw=None):
    if src.startswith("http"):
        req = urllib.request.Request(src.rstrip("/") + "/api/state")
        if pw:
            req.add_header("Authorization", "Basic " + base64.b64encode(("%s:%s" % (user, pw)).encode()).decode())
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    with open(src, encoding="utf-8") as fh:
        return json.load(fh)


def last_closed(server_time):
    """Date of the last session that has closed. ponytail: fixed EST (UTC-5), no holiday calendar;
    right for 2-15 Dec 2026, revisit if the test runs past 24 Dec or into DST."""
    et = datetime.datetime.fromtimestamp(server_time, datetime.timezone.utc) - datetime.timedelta(hours=5)
    return et.date() if et.time() >= datetime.time(16, 5) else et.date() - datetime.timedelta(days=1)


def sessions_done(server_time):
    """Weekdays from START through the last session that has closed."""
    last = last_closed(server_time)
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


def attribute(rows):
    """code -> rows of the test. Only rows with an entry carry `run.code`; a no-signal row takes the code of its date.
    Rows before START are not part of the test. ponytail: a day with two codes takes the first one seen."""
    day_code = {}
    for r in rows:
        c = (r.get("run") or {}).get("code")
        if c:
            day_code.setdefault(r["date"], c)
    codes, excluded = {}, 0
    for r in rows:
        if r["date"] < START.isoformat():
            excluded += 1
            continue
        codes.setdefault((r.get("run") or {}).get("code") or day_code.get(r["date"]) or "sin codigo", []).append(r)
    return codes, excluded


def coverage(cov, last):
    """date -> % of the session's minutes with a successful pass (the formula of notify.py), closed sessions of the test only.
    The count is one per pass, so a runner faster than 60 s can read above 100 %."""
    return {k: round(100.0 * n / max(1, cov.get("_expected_" + k, EXPECTED_MIN)), 1) for k, n in (cov or {}).items()
            if not k.startswith("_expected_") and START.isoformat() <= k <= last.isoformat()}


def summary(state):
    """Everything the Marcador shows, as plain JSON-able data. state is an /api/state document."""
    files = state["files"]
    rows = (files.get("journal") or {}).get("data") or []
    cov_file = (files.get("coverage") or {}).get("data")
    last = last_closed(state["server_time"])
    cov = coverage(cov_file, last)
    codes, excluded = attribute(rows)
    ok = lambda v, bad: None if v is None else not bad(v)
    blocks, total = [], 0.0
    for code, rs in sorted(codes.items(), key=lambda kv: min(r["date"] for r in kv[1])):
        b = block(rs)
        total += b["real_pnl"]
        cv = [cov[d] for d in b["days"] if d in cov]
        b.update(code=code, first=b["days"][0], last=b["days"][-1], refused=[{"date": r["date"], "symbol": r["symbol"]} for r in b["refused"]],
                 err_ok=ok(b["err"], lambda x: x >= MAX_ERR_R), cal_ok=ok(b["p_pred"], lambda x: abs(x - b["p_obs"]) * 100 > MAX_CAL_PP),
                 cov_n=len(cv), cov_mean=mean(cv), cov_min=min(cv) if cv else None, cov_ok=ok(min(cv) if cv else None, lambda x: x < MIN_COVERAGE),
                 small=b["err_n"] < SMALL_N or b["cal_n"] < SMALL_N)
        blocks.append(b)
    weekdays, d = [], START
    while d <= last:
        if d.weekday() < 5:
            weekdays.append(d.isoformat())
        d += datetime.timedelta(days=1)
    worst = min(cov.values()) if cov else None
    left = (((files.get("watch") or {}).get("data") or {}).get("broker") or {}).get("leftover") or {}
    return {"start": START.isoformat(), "sessions_done": min(sessions_done(state["server_time"]), SESSIONS), "sessions_goal": SESSIONS,
            "last_closed": last.isoformat(), "blocks": blocks, "excluded_rows": excluded, "real_pnl_total": total,
            "stop_loss_usd": STOP_LOSS_USD, "loss_stop_hit": total <= STOP_LOSS_USD, "coverage": cov, "coverage_min": worst,
            "coverage_stop_hit": worst is not None and worst < STOP_COVERAGE,
            "coverage_missing": [x for x in weekdays if x not in cov] if cov_file is not None else None,
            "thresholds": {"max_err_r": MAX_ERR_R, "max_cal_pp": MAX_CAL_PP, "min_coverage": MIN_COVERAGE, "stop_coverage": STOP_COVERAGE, "small_n": SMALL_N},
            "leftover_today": [str(p.get("symbol")) for p in left.get("positions") or []]}


def pct(x):
    return "n/d" if x is None else "%.0f %%" % (100 * x)


def render(state):
    sm = summary(state)
    flag = lambda ok: "n/d" if ok is None else ("cumple por ahora" if ok else "NO cumple por ahora")
    out = ["# Marcador del test (criterio: docs/criterio-test.md)", "",
           "Sesion %d de %d cerradas (cuentan desde %s). Si hoy esta en marcha, no cuenta hasta las 16:05 ET." % (sm["sessions_done"], sm["sessions_goal"], sm["start"]),
           "Posiciones olvidadas hoy en la cuenta: %s." % (", ".join(sm["leftover_today"]) or "ninguna")]
    if not sm["blocks"]:
        return "\n".join(out + ["", "El journal esta vacio."])
    if sm["excluded_rows"]:
        out.append("%d filas anteriores al %s quedan fuera del test." % (sm["excluded_rows"], sm["start"]))
    for b in sm["blocks"]:
        out += ["", "## Codigo %s: %s a %s (%d dias con filas)" % (b["code"], b["first"], b["last"], len(b["days"])),
                "- Operaciones: %d (%d liquidadas en el simulador, %d con resultado real)" % (b["trades"], b["settled"], b["real_n"]),
                "- Dinero: simulado %+.2f USD, real %+.2f USD (antes de comisiones), peor caida real %.2f USD" % (b["sim_pnl"], b["real_pnl"], b["real_dd"]),
                "- Criterio 1, ordenes aceptadas: %s" % ("TODAS" if not b["refused"] else "FALTAN: " + ", ".join("%s %s" % (r["date"], r["symbol"]) for r in b["refused"])),
                "- Criterio 1, cobertura de ticks (minimo %.0f %% en cada sesion): %s" % (MIN_COVERAGE, "n/d" if b["cov_min"] is None else "peor %.1f %% sobre %d sesion(es), %s" % (b["cov_min"], b["cov_n"], flag(b["cov_ok"]))),
                "- Criterio 2, error medio |R sim - R real| (limite %.2f R): %s sobre %d operaciones, %s" % (MAX_ERR_R, "n/d" if b["err"] is None else "%.2f R" % b["err"], b["err_n"], flag(b["err_ok"])),
                "- Criterio 3, p(objetivo) predicha %s contra observada %s (margen %d puntos) sobre %d: %s" % (pct(b["p_pred"]), pct(b["p_obs"]), MAX_CAL_PP, b["cal_n"], flag(b["cal_ok"]))]
        if b["small"]:
            out.append("- Aviso: menos de %d operaciones en estas medias; es ruido, no un veredicto." % SMALL_N)
    out += ["", "## Paradas inmediatas",
            "- Perdida real acumulada de 250 USD: acumulado real %+.2f USD (%s)" % (sm["real_pnl_total"], "PARAR" if sm["loss_stop_hit"] else "lejos"),
            "- Cobertura < %.0f %% en alguna sesion: %s" % (STOP_COVERAGE, "n/d" if sm["coverage_min"] is None else "peor %.1f %% (%s)" % (sm["coverage_min"], "PARAR" if sm["coverage_stop_hit"] else "lejos")),
            "- Posicion pasada la noche: no se guarda en ningun fichero; mirar el Telegram de la manana."]
    return "\n".join(out)


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    print(render(load(argv[1], os.environ.get("PANEL_USER", "ivan"), os.environ.get("PANEL_PASSWORD"))))


if __name__ == "__main__":
    main(sys.argv)
