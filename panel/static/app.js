"use strict";
// Read-only panel. Every figure comes from a file in trader/ and says which file and how old.
const $ = (s, r = document) => r.querySelector(s);
const esc = (x) => String(x ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nf = (n, d = 2) => (n == null || isNaN(n)) ? "–" : Number(n).toLocaleString("es-ES", { minimumFractionDigits: d, maximumFractionDigits: d });
const usd = (n, d = 2) => n == null ? "–" : nf(n, d) + " $";
const pct = (p, d = 1) => p == null ? "–" : nf(p * 100, d) + " %";
const sg = (n, d = 2) => (n == null ? "–" : (n > 0 ? "+" : n < 0 ? "-" : "") + nf(Math.abs(n), d));
const ago = (m, now) => { const s = Math.max(0, Math.round(now - m)); return s < 90 ? "hace " + s + " s" : s < 5400 ? "hace " + Math.round(s / 60) + " min" : s < 129600 ? "hace " + Math.round(s / 3600) + " h" : "hace " + Math.round(s / 86400) + " d"; };
const cmd = (c) => "<code>" + esc(c) + "</code>";
const empty = (title, msg, c) => '<div class="empty"><b>' + title + "</b>" + msg + (c ? " Ejecuta " + cmd(c) + "." : "") + "</div>";

let S = null;                 // last good /api/state
let PATHS = {};               // file key -> path inside trader/, from the server
const fwd = (f) => !!((f.journal || f.heartbeat) && !f.entry && !f.plan);   // on the server only the runner's journal exists
const maxAge = () => (S && S.heartbeat_max_age) || 600;

// Source line: which file, how old. The <time> text is filled in by stamp(), so it never forces a repaint.
const fresh = (f, k) => f[k] ? '<p class="src">Fuente: <code>trader/' + esc(PATHS[k] || k) + "</code>, <time data-m=\"" + f[k].mtime + '"></time></p>' : "";
function stamp(now) {
  document.querySelectorAll("time[data-m]").forEach((t) => { const m = +t.dataset.m; t.textContent = ago(m, now); t.dateTime = new Date(m * 1000).toISOString(); });
}

// Repaint a region only when its HTML changed, and give focus back to the same control afterwards.
const cache = {};
function patch(sel, html) {
  if (cache[sel] === html) return;
  const el = $(sel), a = document.activeElement, fid = a && el.contains(a) ? a.dataset.fid : null;
  el.innerHTML = html; cache[sel] = html;
  if (fid) { const t = el.querySelector('[data-fid="' + CSS.escape(fid) + '"]'); if (t) t.focus({ preventScroll: true }); }
}

// ---- New York wall-clock to Madrid
function etDate(day, hhmm) {
  const [y, m, d] = day.split("-").map(Number), [h, mi] = hhmm.split(":").map(Number), want = Date.UTC(y, m - 1, d, h, mi);
  const f = new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", hourCycle: "h23", year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "numeric" });
  let t = want;
  for (let i = 0; i < 2; i++) { const p = Object.fromEntries(f.formatToParts(new Date(t)).map((x) => [x.type, x.value])); t -= Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute) - want; }
  return new Date(t);
}
const madrid = (day, hhmm) => (hhmm ? etDate(day, hhmm).toLocaleTimeString("es-ES", { timeZone: "Europe/Madrid", hour: "2-digit", minute: "2-digit" }) : "–");
const longDay = (iso) => new Date(iso + "T12:00:00Z").toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" });

// ---- forward test: Hoy / Historial / Reglas
const TABS = [["hoy", "Hoy"], ["historial", "Historial"], ["marcador", "Marcador"], ["reglas", "Reglas"]];
const flt = { sym: "all", kind: "all", period: "all" };
const openRows = new Set();
let etab = "hoy";             // tab when the test is embedded in the local flow page
const OUT = { target: "Objetivo alcanzado", stop: "Saltó el stop", close: "Cerrada al final de la sesión", no_data: "Sin datos para cerrarla" };
const STATUS = { open: "Abierta", settled: "Liquidada", blocked: "Bloqueada", no_trade: "Sin señal" };
const ST = { filled: "ejecutada", accepted: "aceptada", new: "aceptada", pending_new: "aceptada", partially_filled: "ejecutada en parte", canceled: "cancelada", rejected: "rechazada", expired: "caducada" };
const EXIT = { target: "objetivo", stop: "stop", close: "cierre a la hora límite" };
const flatBy = (f) => {   // the day's own journal row knows early-close days; config is the fallback
  const w = f.watch && f.watch.data, r = w && ((f.journal && f.journal.data) || []).find((x) => x.date === w.date && x.until);
  return (r && r.until) || (f.config && f.config.data.flat_by) || "15:55";
};

function symbolLine(sym, row, w) {   // -> [headline, detail, right-hand figure]
  if (row) {
    if (row.status === "open") return ["Dentro desde las " + madrid(row.date, row.entry_time) + " a " + usd(row.entry), "Stop " + usd(row.stop) + " · Objetivo " + usd(row.target) + " · " + esc(row.shares) + " acciones", "Abierta"];
    if (row.status === "settled") return [OUT[row.outcome] || "Liquidada", "Entró a " + usd(row.entry) + " y salió a " + usd(row.exit_price), row.R != null ? sg(row.R) + " R · " + sg(row.pnl) + " $" : ""];
    if (row.status === "blocked") return ["Hubo rotura, pero el control de riesgo la bloqueó", row.reason || "", "Bloqueada"];
    return ["Hoy no hubo rotura", "Ninguna vela cerró por encima del rango de apertura antes de la hora límite.", "Sin señal"];
  }
  const s = w && w.symbols && w.symbols[sym];
  if (s && s.status === "waiting" && s.level != null) {
    const gap = s.last ? s.last.close - s.level : null;
    return ["Esperando la rotura", s.last ? "Última vela de 5 min: " + usd(s.last.close) + ", " + usd(Math.abs(gap)) + (gap < 0 ? " por debajo" : " por encima") + " de la línea (" + usd(s.level) + ")" : "Línea de rotura en " + usd(s.level), ""];
  }
  if (s && s.status === "expired") return ["Hoy no hubo rotura", "Se pasó la hora límite de entrada.", "Sin señal"];
  if (s && s.status === "no-data") return ["Sin datos de Yahoo todavía", s.reason || "", ""];
  const ph = w && w.phase;
  return [ph === "pre-open" ? "Esperando a que abra el mercado" : ph === "forming" ? "Formando el rango de apertura" : ph === "closed" ? "Mercado cerrado" : "Sin datos todavía", "", ""];
}

// Today's list is grouped by state, so what needs a look (open, blocked, waiting) is not buried under "no signal".
const GROUPS = [["open", "Abiertas"], ["settled", "Liquidadas"], ["blocked", "Bloqueadas por el control de riesgo"], ["waiting", "Esperando la rotura"], ["nodata", "Sin datos de Yahoo todavía"], ["quiet", "Sin señal"], ["idle", ""]];
function groupOf(row, w, sym) {
  if (row) return row.status === "open" ? "open" : row.status === "settled" ? "settled" : row.status === "blocked" ? "blocked" : "quiet";
  const s = w && w.symbols && w.symbols[sym];
  if (s && s.status === "waiting" && s.level != null) return "waiting";
  if (s && s.status === "expired") return "quiet";
  if (s && s.status === "no-data") return "nodata";
  return "idle";   // nothing to say about the symbol yet: its headline is the market phase
}

function headline(f, now) {
  const w = f.watch && f.watch.data, hb = f.heartbeat;
  const warn = hb && now - hb.mtime > maxAge() ? '<p class="banner bad" role="alert"><b>El vigía no responde</b> desde ' + ago(hb.mtime, now) + ". Si no vuelve solo, hay que reiniciar la app en Coolify.</p>" : "";
  const jr = f.journal, jbad = !jr && hb ? "<b>No se puede leer el diario</b> (journal.jsonl falta o está dañado) aunque el vigía está activo." : jr && jr.bad ? "<b>El diario tiene " + esc(jr.bad) + " línea(s) dañada(s)</b>: se ignoran, pero conviene revisarlas." : "";
  const live = w && ["forming", "watching", "cutoff"].includes(w.phase), wAge = f.watch ? now - f.watch.mtime : 0;
  const tick = (jbad ? '<p class="banner bad" role="alert">' + jbad + "</p>" : "") + (live && wAge > 180 ? '<p class="banner warn" role="alert"><b>El estado de la sesión no se actualiza</b> desde ' + ago(f.watch.mtime, now) + ". Los datos de abajo pueden estar atrasados.</p>" : "") +
    (hb && (hb.errors > 0 || hb.last_error) ? '<p class="banner warn" role="alert"><b>El vigía tiene ticks fallidos</b>' + (hb.errors ? " (" + esc(hb.errors) + " seguidos)" : "") + (hb.last_error ? ": " + esc(hb.last_error) : "") + ".</p>" : "") +
    (w && Array.isArray(w.alerts) ? w.alerts.map((a) => '<p class="banner warn" role="alert">' + esc(a) + "</p>").join("") : "");
  if (!w) return warn + tick + '<h2 class="headline">Esperando al vigía</h2><p class="sub">Todavía no ha publicado su primer estado.</p>';
  const d = w.date, from = madrid(d, w.entries_from), until = madrid(d, w.entries_until);
  const M = {
    closed: ["Mercado cerrado", (w.closed_reason === "weekend" ? "Es fin de semana." : w.closed_reason ? "Hoy es festivo en la bolsa de EE. UU." : "") + (w.next_open ? " Próxima sesión: " + longDay(w.next_open.slice(0, 10)) + ", abre a las " + madrid(w.next_open.slice(0, 10), w.next_open.slice(11)) + " (Madrid)." : "")],
    "pre-open": ["El mercado abre hoy a las " + madrid(d, w.opens) + " (Madrid)", "Las entradas se vigilan de " + from + " a " + until + " (Madrid), cuando ya hay rango de apertura."],
    forming: ["Se está formando el rango de apertura", "Los primeros 15 minutos fijan el máximo y el mínimo de cada valor. A las " + from + " (Madrid) empieza la vigilancia."],
    watching: ["Vigilando " + new Set([...((S && S.symbols) || []), ...Object.keys(w.symbols || {})]).size + " valores", "Hay entrada si una vela de 5 minutos cierra por encima del máximo del rango. Entradas hasta las " + until + " (Madrid)."],
    cutoff: ["Ya no se aceptan entradas nuevas hoy", "Las operaciones abiertas se cierran a las " + madrid(d, flatBy(f)) + " (Madrid), antes del cierre."],
    "after-close": ["Sesión terminada", "Las operaciones abiertas se liquidan con las velas reales a los pocos minutos del cierre."],
  }[w.phase] || ["", ""];
  return warn + tick + '<h2 class="headline">' + esc(M[0]) + "</h2>" + (M[1] ? '<p class="sub">' + esc(M[1]) + "</p>" : "");
}

function progress() {   // the one session count: closed weekdays since the test began, computed by tools/marcador.py
  const m = S && S.marcador;
  if (!m || m.error) return "";
  return '<h3>Progreso del test</h3><progress max="' + m.sessions_goal + '" value="' + m.sessions_done + '" aria-label="Sesiones cerradas"></progress><p class="note num">' + m.sessions_done + " de " + m.sessions_goal + " sesiones cerradas, contadas desde el " + esc(longDay(m.start)) + '.</p><p class="note"><button type="button" class="linkbtn" data-tab="marcador" data-fid="go:marcador">Ver el marcador</button></p>';
}

function viewToday(f, now) {
  const w = f.watch && f.watch.data, rows = (f.journal && f.journal.data) || [];
  const idle = w && (w.phase === "closed" || w.phase === "pre-open") && rows.length;   // nothing to watch yet: show the last session
  const today = idle ? rows.map((r) => r.date).sort().pop() : w && w.date;
  const lastDay = idle ? "<h3>Última sesión: " + esc(longDay(today)) + "</h3>" : "";
  // The watcher stops reporting a symbol once it has a journal row, so the list is the union of both.
  const syms = [...new Set([...((S && S.symbols) || []), ...Object.keys((w && w.symbols) || {}), ...rows.filter((r) => r.date === today).map((r) => r.symbol)])].sort();
  const items = syms.map((sym) => {
    const row = rows.find((x) => x.date === today && x.symbol === sym), [h, d, r] = symbolLine(sym, row, w);
    return { g: groupOf(row, w, sym), h, html: '<li class="line"><span class="sym">' + esc(sym) + '</span><span class="what"><b>' + esc(h) + "</b>" + (d ? "<span>" + esc(d) + "</span>" : "") + '</span><span class="fig num">' + esc(r) + "</span></li>" };
  });
  const groups = GROUPS.map(([id, t]) => [t, items.filter((i) => i.g === id)]).filter((g) => g[1].length);
  const list = groups.length === 1 ? '<ul class="rows">' + groups[0][1].map((i) => i.html).join("") + "</ul>" :
    groups.map(([t, xs]) => '<h3 class="dayhead"><span>' + esc(t || xs[0].h) + '</span><span class="num">' + xs.length + '</span></h3><ul class="rows">' + xs.map((i) => i.html).join("") + "</ul>").join("");
  const bk = w && w.broker && w.broker.fatal ? '<p class="banner bad" role="alert"><b>La cuenta de Alpaca no es paper:</b> el vigía no toca nada en ella. ' + esc(w.broker.error) + "</p>" : w && w.broker ? (w.broker.ok ? '<p class="note">Alpaca paper conectada' + (w.broker.equity != null ? ", cuenta de " + usd(w.broker.equity, 0) : "") + ". Las órdenes se envían solas a la cuenta de prueba.</p>" : '<p class="banner warn" role="status"><b>Alpaca paper desactivada:</b> ' + esc(w.broker.error) + ". Se sigue anotando solo en simulado.</p>") : "";
  const lo = w && w.broker && w.broker.leftover, so = w && w.broker && w.broker.sweep_error;
  const left = (lo ? '<p class="banner warn" role="alert"><b>Había posiciones abiertas en Alpaca fuera de una operación</b> (' + esc((lo.positions || []).map((p) => (p && (p.symbol || p.sym)) || p).join(", ")) + "): el vigía las cerró a las " + esc(new Date(lo.at).toLocaleTimeString("es-ES", { timeZone: "Europe/Madrid", hour: "2-digit", minute: "2-digit" })) + " (Madrid).</p>" : "") +
    (so ? '<p class="banner warn" role="alert"><b>No se pudo comprobar si quedan posiciones abiertas:</b> ' + esc(so) + "</p>" : "");
  return headline(f, now) + bk + left + lastDay + (items.length ? list : empty("Sin valores todavía", "El vigía aún no ha publicado qué valores mira.")) + progress() + fresh(f, "watch") + fresh(f, "heartbeat");
}

const lag = (b, r) => (r && r.entry_at && b.submitted_at ? Math.round((new Date(b.submitted_at) - new Date(r.entry_at)) / 1000) : null);
function brokerRows(b, r) {
  if (!b) return "";
  if (b.skipped) return "<dt>Alpaca paper</dt><dd>No se espejó: " + esc(b.skipped) + "</dd>";
  if (b.error && !b.id) return "<dt>Alpaca paper</dt><dd>No se envió la orden tras " + esc(b.attempts || 1) + " intento(s): " + esc(b.error) + "</dd>";
  if (!b.id && b.cid) return "<dt>Alpaca paper</dt><dd>Orden preparada, todavía sin enviar" + (b.attempts ? " (" + esc(b.attempts) + " intento(s))" : "") + "</dd>";
  const k = (t, v) => "<dt>" + t + "</dt><dd>" + v + "</dd>";
  return k("Alpaca paper", "orden " + esc(ST[b.status] || b.status || "enviada") + (b.last_error ? ' <span class="note">(' + esc(b.last_error) + ")</span>" : "") + (b.reconcile_pending ? ' <span class="note">(pendiente de conciliar con el broker)</span>' : "")) +
    (lag(b, r) != null ? k("Orden enviada", lag(b, r) + " s después de cerrar la vela del disparo") : "") +
    (b.fill_price != null ? k("Entrada real", usd(b.fill_price) + (b.slippage != null ? " (" + sg(b.slippage) + " $ frente a la simulada)" : "")) : "") +
    (b.exit_price != null ? k("Salida real", usd(b.exit_price) + " · " + (EXIT[b.exit_reason] || "")) : "") +
    (b.R != null ? k("Resultado real", sg(b.R) + " R · " + sg(b.pnl) + " $") : "");
}

function rowHtml(r) {
  const id = r.date + r.symbol, head = r.status === "settled" ? OUT[r.outcome] || "Liquidada" : r.status === "open" ? "Dentro, pendiente de liquidar" : r.status === "blocked" ? "Hubo rotura, pero el control de riesgo la frenó" : "Ese día no hubo rotura";
  const sub = r.entry != null ? "Entró a " + usd(r.entry) + " a las " + madrid(r.date, r.entry_time) + " (Madrid)" : esc(r.status === "blocked" ? r.reason || "" : "");
  const fig = r.R != null ? sg(r.R) + " R · " + sg(r.pnl) + " $" : STATUS[r.status];
  let det = "";
  if (r.entry != null) {
    const orr = r.opening_range, tm = r.tm, h = r.hist;
    det = '<dl class="num"><dt>Por qué entró</dt><dd>La vela de las ' + esc(r.entry_time) + " ET cerró en " + usd(r.entry) + (orr ? ", por encima del máximo del rango de apertura (" + usd(orr.high) + ")." : ".") + "</dd>" +
      "<dt>Plan</dt><dd>Stop " + usd(r.stop) + " (mitad del rango) · objetivo " + usd(r.target) + " (2 veces el riesgo) · " + esc(r.shares) + " acciones" + (r.shares_sized && r.shares_sized !== r.shares ? " (recortadas desde " + esc(r.shares_sized) + " para dejar margen de deslizamiento)" : "") + " · pérdida máx. " + usd(r.max_loss) + "</dd>" +
      (r.capital ? "<dt>Capital usado</dt><dd>" + usd(r.capital, 0) + "</dd>" : "") +
      (tm ? "<dt>Time Machine</dt><dd>" + pct(tm.p_target, 0) + " objetivo primero, " + pct(tm.p_stop, 0) + " stop primero, " + pct(tm.p_neither, 0) + " ninguno (" + nf(tm.replays, 0) + " simulaciones con las últimas " + esc(tm.pool_sessions) + " sesiones)</dd>" : r.tm_error ? "<dt>Time Machine</dt><dd>No se pudo calcular: " + esc(r.tm_error) + "</dd>" : "") +
      (h ? "<dt>Mismo patrón en el pasado</dt><dd>" + esc(h.triggered) + " veces en " + esc(h.sessions) + " sesiones; R medio " + sg(h.avg_R, 3) + "</dd>" : "") +
      (r.R != null ? "<dt>Cómo acabó</dt><dd>" + esc(OUT[r.outcome] || "") + ", salida a " + usd(r.exit_price) + "</dd>" : "") + brokerRows(r.broker, r) + (r.run && r.run.code ? "<dt>Versión del código</dt><dd><code>" + esc(r.run.code) + "</code></dd>" : "") + "</dl>";
  } else det = '<p class="note">' + esc(r.reason || "") + "</p>";
  return '<li' + (r.status === "no_trade" ? ' class="quiet"' : "") + '><details class="line" data-id="' + esc(id) + '"' + (openRows.has(id) ? " open" : "") + '><summary data-fid="d:' + esc(id) + '"><span class="sym">' + esc(r.symbol) + '<span class="day num">' + esc(r.date.slice(5).replace("-", "/")) + '</span></span><span class="what"><b>' + esc(head) + "</b>" + (sub ? "<span>" + sub + "</span>" : "") + '</span><span class="fig num">' + esc(fig) + "</span></summary>" + det + "</details></li>";
}

function seg(label, key, opts) {
  return '<div class="seg" role="group" aria-label="' + label + '">' + opts.map(([v, t]) => '<button type="button" data-f="' + key + '" data-v="' + esc(v) + '" data-fid="f:' + key + ":" + esc(v) + '" aria-pressed="' + (flt[key] === v) + '">' + esc(t) + "</button>").join("") + "</div>";
}

// Cumulative series, oldest first: real axes and labels, every point carries its own <title>, o.floor draws the stop line.
const critRow = (title, detail, fig) => '<li class="line crit"><span class="what"><b>' + title + "</b>" + (detail ? "<span>" + detail + "</span>" : "") + '</span><span class="fig">' + fig + "</span></li>";
function curve(items, o) {
  let cum = 0; const pts = items.map((it) => ({ v: (cum += it.v), r: it.r })), fl = o.floor == null ? null : o.floor;
  const W = Math.max(280, Math.min(640, ($("#app").clientWidth || 640) - 2)), H = 160, L = 56, R = 64, T = 12, B = 26;   // R leaves room for the end label beside the last point
  const lo = Math.min(0, fl == null ? 0 : fl, ...pts.map((p) => p.v)), hi = Math.max(0, ...pts.map((p) => p.v)), span = hi - lo || 1;
  const y = (v) => (T + (H - T - B) * (1 - (v - lo) / span)).toFixed(1), x = (i) => (L + (W - L - R) * (i / (pts.length - 1))).toFixed(1);
  const lab = (v) => (v === 0 ? "0" : sg(v, o.dec)) + " " + o.unit;
  const ticks = [...new Set([hi, 0, lo])].map((v) => '<line class="' + (v === 0 ? "zero" : "grid") + '" x1="' + L + '" x2="' + (W - R) + '" y1="' + y(v) + '" y2="' + y(v) + '"/><text x="' + (L - 8) + '" y="' + (+y(v) + 4) + '" text-anchor="end" class="num">' + lab(v) + "</text>").join("");
  const stop = fl == null ? "" : '<line class="stop" x1="' + L + '" x2="' + (W - R) + '" y1="' + y(fl) + '" y2="' + y(fl) + '"/><text x="' + (L + 6) + '" y="' + (+y(fl) - 5) + '" class="stoplab num">Parada ' + lab(fl) + "</text>";
  const last = pts[pts.length - 1];
  return '<svg class="curve" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + esc(o.aria) + ": " + nf(last.v) + " " + esc(o.unit) + " tras " + pts.length + " operaciones, entre " + esc(pts[0].r.date) + " y " + esc(last.r.date) + (fl == null ? "" : ", con la parada en " + sg(fl, 0) + " " + esc(o.unit)) + '">' + ticks + stop +
    '<polyline points="' + pts.map((p, i) => x(i) + "," + y(p.v)).join(" ") + '"/>' +
    pts.map((p, i) => '<circle cx="' + x(i) + '" cy="' + y(p.v) + '" r="3"><title>' + esc(p.r.symbol + " " + p.r.date + ": " + sg(p.v) + " " + o.unit + " acumulado") + "</title></circle>").join("") +
    '<text x="' + L + '" y="' + (H - 6) + '" text-anchor="start" class="num">' + esc(pts[0].r.date.slice(5).replace("-", "/")) + '</text><text x="' + (W - R) + '" y="' + (H - 6) + '" text-anchor="end" class="num">' + esc(last.r.date.slice(5).replace("-", "/")) + "</text>" +
    '<text x="' + (W - R + 8) + '" y="' + (+y(last.v) + 4) + '" text-anchor="start" class="end num">' + sg(last.v) + " " + esc(o.unit) + "</text></svg>";
}

function viewHistory(f) {
  const all = (f.journal && f.journal.data) || [];
  if (!all.length) return "<h2>Historial</h2>" + empty("Todavía no hay operaciones", "Cada sesión aparecerá aquí, también las que acaban sin señal.");
  const syms = [...new Set(all.map((r) => r.symbol))].sort(), last = [...new Set(all.map((r) => r.date))].sort().slice(-7);
  const rows = all.filter((r) => (flt.sym === "all" || r.symbol === flt.sym) && (flt.kind === "all" || (flt.kind === "trade" ? r.entry != null : r.entry == null)) && (flt.period === "all" || last.includes(r.date)))
    .sort((a, b) => (a.date + a.symbol < b.date + b.symbol ? 1 : -1));
  const done = rows.filter((r) => r.status === "settled" && r.R != null), cnt = (o) => done.filter((r) => r.outcome === o).length;
  const chron = done.slice().reverse(), total = chron.reduce((s, r) => s + r.R, 0);
  const both = done.filter((r) => r.broker && r.broker.R != null), av = (xs, g) => xs.reduce((s, r) => s + g(r), 0) / xs.length;
  const codes = [...new Set(both.map((r) => (r.run && r.run.code) || "sin código"))];
  const bro = both.length ? "<h3>Simulado frente a Alpaca paper</h3>" + '<ul class="rows">' + codes.map((c) => {
    const xs = both.filter((r) => ((r.run && r.run.code) || "sin código") === c);
    return critRow("Código <code>" + esc(c) + "</code>", xs.length + " operaciones con orden real · R medio simulado " + sg(av(xs, (r) => r.R)) + ", real " + sg(av(xs, (r) => r.broker.R)) + " · resultado simulado " + sg(xs.reduce((s, r) => s + r.pnl, 0)) + " $, real " + sg(xs.reduce((s, r) => s + r.broker.pnl, 0)) + " $ · deslizamiento medio de entrada " + sg(av(xs, (r) => r.broker.slippage || 0), 3) + " $", "");
  }).join("") + '</ul><p class="note">Cada versión del código va aparte: el criterio pide una sola durante las 10 sesiones.</p>' : "";
  const sum = done.length ? '<dl class="num"><dt>Operaciones liquidadas</dt><dd>' + done.length + "</dd><dt>Objetivo / stop / cierre</dt><dd>" + cnt("target") + " / " + cnt("stop") + " / " + cnt("close") + "</dd><dt>Resultado acumulado</dt><dd>" + sg(total) + " R · " + sg(done.reduce((s, r) => s + (r.pnl || 0), 0)) + " $</dd></dl>" : '<p class="note">Aún no hay operaciones liquidadas con estos filtros.</p>';
  const byDay = [...new Set(rows.map((r) => r.date))].map((d) => {
    const dr = rows.filter((r) => r.date === d), net = dr.filter((r) => r.R != null).reduce((s, r) => s + r.R, 0), any = dr.some((r) => r.R != null);
    return '<h3 class="dayhead"><span>' + esc(longDay(d)) + "</span><span class=\"num\">" + (any ? sg(net) + " R" : dr.some((r) => r.status === "open") ? "operación abierta" : dr.every((r) => r.status === "no_trade") ? "sin señal" : "sin operaciones liquidadas") + '</span></h3><ul class="rows">' + dr.map(rowHtml).join("") + "</ul>";
  }).join("");
  return "<h2>Historial</h2>" + '<div class="filters">' + seg("Valor", "sym", [["all", "Todos"]].concat(syms.map((s) => [s, s]))) + seg("Mostrar", "kind", [["all", "Todo"], ["trade", "Operaciones"], ["none", "Sin señal"]]) + seg("Periodo", "period", [["all", "Todo"], ["7", "7 sesiones"]]) + "</div>" +
    '<div class="cols"><div>' + sum + bro + (done.length ? '<p class="note">1 R es lo que se arriesgaba en cada operación (la distancia hasta el stop). R simulado: velas reales, sin deslizamiento. El resultado de la cuenta Alpaca paper va aparte, como «real».</p>' : "") + "</div></div>" +
    (chron.length > 1 ? curve(chron.map((r) => ({ v: r.R, r })), { unit: "R", dec: 1, aria: "Ganancia acumulada" }) : "") + (byDay || '<ul class="rows"><li class="line"><span class="what"><b>Nada con estos filtros</b></span></li></ul>') + fresh(f, "journal");
}

function limitRows(x, eff) {   // x: effective config when the bot has the account's equity, else the base file
  const cap = eff ? x.budget : null, o = (eff ? "config.effective.json: " : "config.json: "), pc = (v) => (cap ? nf((v / cap) * 100, 2) + " %" : "–");
  const money = (label, key, dec) => [label, usd(x[key], dec), key === "budget" ? (cap ? "100 %" : "–") : pc(x[key]), o + key];
  return [money(eff ? "Capital de la cuenta (equity)" : "Presupuesto, sin cuenta conectada", "budget", 0), money("Pérdida máx. por operación", "max_loss_per_trade_usd", 2), money("Pérdida máx. diaria", "max_daily_loss_usd", 2)]
    .concat(x.max_exposure_usd != null ? [money("Exposición máxima a la vez", "max_exposure_usd", 0)] : [])
    .concat([money("Tamaño máx. de una orden", "max_order_usd", 0)])
    .concat([["Operaciones al día", esc(x.max_trades_per_day), "–", "max_trades_per_day"], ["Entradas", esc(x.no_entries_before) + " – " + esc(x.no_entries_after) + " ET", "–", "no_entries_before, no_entries_after"], ["Cierre obligatorio", esc(x.flat_by) + " ET", "–", "flat_by"],
      ["Recompensa / riesgo mínimo", nf(x.min_reward_risk, 1), "–", "min_reward_risk"], ["Margen, cortos, opciones", [x.allow_margin, x.allow_short, x.allow_options].every((v) => !v) ? "desactivados" : "revisar config", "–", "allow_margin, allow_short, allow_options"]]);
}
function limitsTable(f) {
  const e = f.effective && f.effective.data, x = e || (f.config && f.config.data);
  if (!x) return empty("Sin límites propios", "No hay <code>trader/config.json</code>: se usan los valores por defecto de cada skill.");
  const note = e ? '<p class="note">El vigía recalcula los dólares en cada pase como un porcentaje del equity de la cuenta Alpaca paper; la columna «% del capital» es el límite dividido entre el capital.</p>' :
    '<p class="note">Valores base de <code>config.json</code>. Sin capital de la cuenta (el vigía aún no lo ha leído o el espejo está apagado) estos dólares son solo la referencia sin bróker, no lo que se aplica con la cuenta conectada.</p>';
  return '<div class="tablewrap" role="region" aria-label="Límites de riesgo" tabindex="0"><table><caption class="sr-only">Límites de riesgo</caption><thead><tr><th scope="col">Regla</th><th scope="col" class="r">Valor</th><th scope="col" class="r">% del capital</th><th scope="col">Origen</th></tr></thead><tbody>' +
    limitRows(x, !!e).map(([k, v, p, o]) => "<tr><td>" + k + '</td><td class="r num">' + v + '</td><td class="r num">' + p + '</td><td class="origin">' + o + "</td></tr>").join("") + "</tbody></table></div>" + note + fresh(f, e ? "effective" : "config");
}

function viewRules(f) {
  const w = f.watch && f.watch.data, e = f.effective && f.effective.data, c = e || (f.config && f.config.data), d = (w && w.date) || new Date().toISOString().slice(0, 10);
  const t = (hhmm) => madrid(d, hhmm) + " Madrid (" + hhmm + " ET)", reps = (((f.journal && f.journal.data) || []).map((r) => r.tm && r.tm.replays).filter(Boolean).pop());
  const steps = [
    "El mercado abre a las " + t((w && w.opens) || "09:30") + ". Los primeros 15 minutos fijan el rango de apertura: su máximo y su mínimo.",
    "De " + t((c && c.no_entries_before) || "09:45") + " a " + t((c && c.no_entries_after) || "15:30") + " se vigila cada valor. Si una vela de 5 minutos cierra por encima del máximo del rango, hay entrada.",
    "El stop se pone a mitad del rango y el objetivo al doble de lo que se arriesga.",
    "El Time Machine simula " + (reps ? nf(reps, 0) : "miles de") + " desenlaces del resto del día y se anota su previsión antes de saber el resultado.",
    "Se calcula cuántas acciones caben sin pasar de " + (c ? usd(c.max_loss_per_trade_usd, 2) + " de pérdida" : "la pérdida máxima por operación") + ", dejando margen para el deslizamiento, y el control de riesgo da PASS o BLOCK." + (e && e.max_exposure_usd != null ? " También bloquea una orden si el dinero ya invertido más la nueva pasa de " + usd(e.max_exposure_usd, 0) + "." : ""),
    "Si da PASS, la misma orden se envía sola a la cuenta Alpaca paper (dinero ficticio) con su stop y su objetivo.",
    "A las " + t(flatBy(f)) + " se cierra lo que siga abierto; unos minutos después se liquida con las velas reales y se compara con la previsión.",
  ];
  const G = [["Rango de apertura", "Máximo y mínimo de los primeros 15 minutos de la sesión."], ["Rotura", "Una vela de 5 minutos que cierra por encima del máximo del rango."], ["Stop", "Precio al que se abandona la operación para limitar la pérdida."], ["Objetivo", "Precio al que se recoge el beneficio: el doble del riesgo."], ["R", "Unidad de medida: 1 R es lo arriesgado en la operación. +2 R es haber ganado el doble."], ["Time Machine", "Simulación con velas reales pasadas del mismo valor. Es una estimación, no una predicción."], ["Simulado", "Resultado calculado con las velas reales, sin comisiones ni deslizamiento."], ["Real", "Lo que pasó en la cuenta Alpaca paper (dinero ficticio): precios reales de entrada y de salida."]];
  return "<h2>Cómo funciona</h2>" + '<p class="banner">Herramienta de prueba con cuenta paper. No es asesoramiento financiero.</p><ol class="steps">' + steps.map((x) => "<li>" + esc(x) + "</li>").join("") + "</ol>" +
    "<h3>Límites de riesgo</h3>" + limitsTable(f) +
    (f.watch && f.watch.data.code ? '<p class="note">Versión del código del vigía: <code>' + esc(f.watch.data.code) + "</code>. Cada operación anota la que la creó.</p>" : "") +
    "<h3>Palabras que salen en el panel</h3>" + '<dl class="gloss">' + G.map(([k, v]) => "<dt>" + k + "</dt><dd>" + v + "</dd>").join("") + "</dl>";
}

// ---- marcador: the pre-registered criterion, per code version. The numbers come from tools/marcador.py through /api/state.
const word = (ok, yes, no, na) => '<span class="verdict ' + (ok == null ? "NA" : ok ? "PASS" : "BLOCK") + '">' + (ok == null ? na || "Sin datos" : ok ? yes || "Cumple por ahora" : no || "No cumple por ahora") + "</span>";
const dayShort = (iso) => new Date(iso + "T12:00:00Z").toLocaleDateString("es-ES", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
const plural = (n, one, many) => n + " " + (n === 1 ? one : many);
function viewScore(f) {
  const m = S && S.marcador;
  if (!m) return "<h2>Marcador</h2>" + empty("Marcador no disponible", "Este servidor no calcula el marcador.");
  if (m.error) return "<h2>Marcador</h2>" + '<p class="banner bad" role="alert"><b>No se pudo calcular el marcador</b> (' + esc(m.error) + "). El resto del panel sigue funcionando.</p>";
  const T = m.thresholds, rows = (f.journal && f.journal.data) || [];
  const real = rows.filter((r) => r.date >= m.start && r.broker && r.broker.pnl != null).sort((a, b) => ((a.date + (a.entry_at || "")) < (b.date + (b.entry_at || "")) ? -1 : 1));
  const stops = '<ul class="rows">' +
    critRow("Pérdida real acumulada en Alpaca paper", "Ahora " + sg(m.real_pnl_total) + " $ · parada en " + sg(m.stop_loss_usd, 0) + " $", word(!m.loss_stop_hit, "Dentro del límite", "Parada alcanzada")) +
    critRow("Cobertura de la peor sesión", m.coverage_min == null ? "Todavía no hay dato de cobertura" : "Ahora " + nf(m.coverage_min, 1) + " % · parada por debajo del " + nf(T.stop_coverage, 0) + " %", word(m.coverage_min == null ? null : !m.coverage_stop_hit, "Dentro del límite", "Parada alcanzada")) +
    critRow("Posición abierta pasada la noche", "El vigía no guarda este dato en ningún fichero: la única fuente es el aviso de la mañana en Telegram. Con una sola, parada.", word(null, "", "", "No verificable desde el panel")) + "</ul>";
  const blocks = m.blocks.map((b) => {
    const none = b.code === "sin codigo", refused = b.refused.map((x) => x.date + " " + x.symbol).join(", ");
    const head = none ? "Sesiones sin ninguna operación" : "Versión del código <code>" + esc(b.code) + "</code>";
    const sub = esc(b.first === b.last ? dayShort(b.first) : dayShort(b.first) + " a " + dayShort(b.last)) + " (" + plural(b.days.length, "sesión", "sesiones") + " con filas)." + (none ? " No hay código registrado: solo una sesión con alguna entrada lo anota." : "");
    return "<h3>" + head + '</h3><p class="note">' + sub + "</p>" + (b.trades ? '<ul class="rows">' +
      critRow("Órdenes aceptadas por el bróker", b.refused.length ? "Faltan: " + esc(refused) : "Todas las que pasaron el control de riesgo (" + b.trades + ")", word(!b.refused.length)) +
      critRow("Cobertura de ticks en cada sesión", b.cov_min == null ? (b.last > m.last_closed ? "La sesión de hoy todavía no ha cerrado" : "Sin dato de cobertura de estas sesiones") : "Peor sesión " + nf(b.cov_min, 1) + " % (media " + nf(b.cov_mean, 1) + " %) en " + plural(b.cov_n, "sesión", "sesiones") + " · umbral " + nf(T.min_coverage, 0) + " % o más en cada una", word(b.cov_ok)) +
      critRow("Error medio |R simulado - R real|", b.err == null ? "Sin operaciones con resultado real" : nf(b.err, 2) + " R en " + plural(b.err_n, "operación", "operaciones") + " · umbral: menos de " + nf(T.max_err_r, 2) + " R", word(b.err_ok)) +
      critRow("p(objetivo) prevista frente a observada", b.p_pred == null ? "Sin operaciones liquidadas con previsión" : pct(b.p_pred, 0) + " prevista, " + pct(b.p_obs, 0) + " observada, en " + plural(b.cal_n, "operación", "operaciones") + " · margen de " + nf(T.max_cal_pp, 0) + " puntos", word(b.cal_ok)) + "</ul>" +
      (b.settled || b.real_n ? '<dl class="num"><dt>Resultado simulado / real</dt><dd>' + sg(b.sim_pnl) + " $ / " + sg(b.real_pnl) + " $</dd><dt>Peor caída real</dt><dd>" + usd(b.real_dd) + "</dd></dl>" : '<p class="note">Todas las operaciones siguen abiertas: aún no hay resultado.</p>') +
      (b.small && (b.err_n || b.cal_n) ? '<p class="note">Menos de ' + T.small_n + " operaciones en estas medias: es ruido, no un veredicto.</p>" : "") : '<p class="note">Sin operaciones.</p>');
  }).join("");
  const days = Object.keys(m.coverage).sort(), miss = m.coverage_missing && m.coverage_missing.length ? '<p class="note">Sin dato de cobertura en: ' + esc(m.coverage_missing.map(dayShort).join(", ")) + ".</p>" : "";
  return "<h2>Marcador del test</h2>" + '<p class="sub">El criterio se fijó el 2 de diciembre, antes de la primera sesión con el espejo en Alpaca (<code>docs/criterio-test.md</code>). «Cumple por ahora» describe lo que hay hasta hoy, no un veredicto: con pocas operaciones es ruido. Cada versión del código va aparte; los resultados de antes y después de un cambio no se juntan.</p>' +
    '<progress max="' + m.sessions_goal + '" value="' + m.sessions_done + '" aria-label="Sesiones cerradas"></progress><p class="note num">' + m.sessions_done + " de " + m.sessions_goal + " sesiones cerradas, contadas desde el " + esc(longDay(m.start)) + ". La de hoy cuenta cuando cierra.</p>" +
    "<h3>Paradas inmediatas</h3>" + stops + (real.length > 1 ? "<h3>Resultado real acumulado frente a la parada</h3>" + curve(real.map((r) => ({ v: r.broker.pnl, r })), { unit: "$", dec: 0, aria: "Resultado real acumulado", floor: m.stop_loss_usd }) : "") +
    blocks + (days.length ? '<h3>Cobertura por sesión cerrada</h3><dl class="num">' + days.map((d) => "<dt>" + esc(dayShort(d)) + "</dt><dd>" + nf(m.coverage[d], 1) + " %</dd>").join("") + "</dl>" + miss + '<p class="note">Un pase correcto por cada minuto de sesión, sobre los minutos esperados. El contador no se acota a 100 %.</p>' : miss) +
    (m.excluded_rows ? '<p class="note">' + plural(m.excluded_rows, "fila del diario es anterior", "filas del diario son anteriores") + " al " + esc(longDay(m.start)) + " y no cuenta.</p>" : "") + fresh(f, "journal") + fresh(f, "coverage");
}

function forward(f, now, embedded) {
  const v = embedded ? etab : TABS.some(([k]) => k === location.hash.slice(1)) ? location.hash.slice(1) : "hoy";
  const tabs = '<div class="tabs" role="tablist" aria-label="Test de reglas">' + TABS.map(([k, t]) => '<button type="button" role="tab" id="tab-' + k + '" data-tab="' + k + '" data-fid="t:' + k + '" aria-selected="' + (k === v) + '" aria-controls="tabpanel" tabindex="' + (k === v ? 0 : -1) + '">' + t + "</button>").join("") + "</div>";
  return tabs + '<div role="tabpanel" id="tabpanel" aria-labelledby="tab-' + v + '" tabindex="0">' + (v === "hoy" ? viewToday(f, now) : v === "historial" ? viewHistory(f) : v === "marcador" ? viewScore(f) : viewRules(f)) + "</div>";
}

// ---- local flow: the nine steps are the front page
function steps(f) {
  const w = f.watchlist, e = f.entry, p = f.plan, t = f.timemachine, o = f.orders, r = f.risk, b = f.broker, n = f.news, a = f.alerts;
  const hits = w && w.data.hits ? w.data.hits.length : 0, st = { triggered: "activada", waiting: "en espera", expired: "caducada" };
  return [
    ["Scanner", w, "watchlist", "watchlist", hits + " setups"], ["Noticias", n, "watchlist", "news", "revisadas"],
    ["Entrada", e, "operacion", "entry", e && e.data.symbol + " " + (st[e.data.status] || e.data.status)], ["Salida", p, "operacion", "plan", p && p.data.symbol + ", stop " + p.data.stop],
    ["Time Machine", t, "operacion", "timemachine", t && t.data.plan.symbol], ["Tamaño", o, "orden", "orders", o && (o.data.orders || []).length + " orden"],
    ["Riesgo", r, "orden", "risk", r && r.data.pass + " pasa, " + r.data.block + " bloqueada", r && r.data.block > 0], ["Broker", b, "orden", "broker", "registro"],
    ["Alertas", a, "alertas", "alerts", a && (a.data.rules || []).length + " reglas"],
  ];
}
function flow(f, now) {
  const S9 = steps(f), done = S9.filter((s) => s[1]).length, next = S9.findIndex((s) => !s[1]);
  const li = S9.map(([label, file, to, key, detail, bad], i) => {
    const word = bad ? ["bad", "Bloqueado"] : file ? ["done", "Hecho"] : ["todo", "Pendiente"];
    return '<li' + (i === next ? ' aria-current="step"' : "") + '><span class="n num">' + (i + 1) + '</span><span class="what"><a href="#' + to + '">' + label + "</a><span>" + (file ? esc(detail) + " · <code>" + esc(PATHS[key] || key) + "</code>" : "sin ejecutar") + '</span></span><span class="state ' + word[0] + '">' + word[1] + '</span><span class="age">' + (file ? '<time data-m="' + file.mtime + '"></time>' : "") + "</span></li>";
  }).join("");
  return '<section id="flujo"><h2>Flujo de la operación</h2><p class="sub num">' + done + " de " + S9.length + " pasos con datos" + (next >= 0 ? ". El siguiente es " + S9[next][0] + "." : ".") + '</p><progress max="' + S9.length + '" value="' + done + '" aria-label="Pasos con datos"></progress><ol class="flow">' + li + "</ol></section>";
}

function trade(f) {
  const e = f.entry && f.entry.data, p = f.plan && f.plan.data;
  if (!e && !p) return "<h2>Operación</h2>" + empty("Todavía no hay entrada ni plan", "El plan sale de la entrada y del stop.", "/trader-entry y /trader-exit");
  const x = p || e, rows = [], add = (k, v) => v != null && rows.push("<dt>" + k + "</dt><dd>" + v + "</dd>");
  const st = e ? '<span class="status ' + esc(e.status) + '">' + ({ triggered: "Activada", waiting: "En espera", expired: "Caducada" }[e.status] || esc(e.status)) + "</span>" : "";
  if (e) { add("Setup", esc(e.setup)); add("Rango de apertura", usd(e.opening_range.low) + " – " + usd(e.opening_range.high)); add("Entrada", usd(e.price) + " a las " + esc(e.time) + " ET"); }
  if (p) { add("Stop", usd(p.stop) + ' <span class="muted">(' + esc(p.stop_label) + ")</span>"); add("Objetivo", usd(p.target) + ' <span class="muted">(' + esc(p.target_label) + ")</span>"); add("Riesgo por acción", usd(p.risk_per_share)); add("Recompensa / riesgo", nf(p.reward_risk) + " : 1"); add("Fuera antes de las", esc(p.flat_by) + " ET"); }
  return "<h2>Operación</h2>" + '<div class="lead"><strong>' + esc(x.symbol) + "</strong>" + st + '<span class="muted">' + (x.side === "buy" ? "largo" : "corto") + " · " + esc(x.date) + "</span></div><dl>" + rows.join("") + "</dl>" +
    (e && e.reason ? '<p class="note">' + esc(e.reason) + "</p>" : "") + fresh(f, e ? "entry" : "plan");
}

function odds(f) {
  const t = f.timemachine && f.timemachine.data;
  if (!t) return "<h2>Time Machine</h2>" + empty("Sin simulación todavía", "Repite el resto de la sesión con velas pasadas.", "/trader-timemachine");
  const m = t.mc, h = t.history;
  const pe = Math.max(m.p_target, 0.002), ps = Math.max(m.p_stop, 0.002), pn = Math.max(m.p_neither, 0.002), tot = pe + ps + pn;
  const w = (v) => (v / tot * 100).toFixed(2);
  return "<h2>Time Machine</h2>" +
    '<p class="sub">' + nf(m.replays, 0) + " repeticiones del resto de la sesión, con velas de " + esc(t.plan.symbol) + " de las últimas " + esc(m.pool_sessions) + " sesiones. Es una simulación, no una predicción.</p>" +
    '<svg class="bar" role="img" aria-label="Objetivo ' + pct(m.p_target) + ", stop " + pct(m.p_stop) + ", ninguno " + pct(m.p_neither) + '" preserveAspectRatio="none" viewBox="0 0 100 10"><rect class="t" x="0" y="0" width="' + w(pe) + '" height="10"/><rect class="s" x="' + (+w(pe) + 0.4) + '" y="0" width="' + Math.max(0, w(ps) - 0.4) + '" height="10"/><rect class="n" x="' + (+w(pe) + +w(ps) + 0.8) + '" y="0" width="' + Math.max(0, w(pn) - 0.8) + '" height="10"/></svg>' +
    '<div class="legend num"><div><b>' + pct(m.p_target) + "</b><span>Objetivo primero</span></div><div><b>" + pct(m.p_stop) + "</b><span>Stop primero</span></div><div><b>" + pct(m.p_neither) + "</b><span>Ninguno al cierre</span></div></div>" +
    (h ? '<dl class="num"><dt>Mismo setup en el histórico</dt><dd>' + esc(h.triggered) + " veces en " + esc(h.sessions) + " sesiones</dd><dt>Objetivo / stop / cierre</dt><dd>" + h.target + " / " + h.stop + " / " + h.close + "</dd><dt>R medio, histórico</dt><dd>" + nf(h.avg_R, 3) + "</dd><dt>R medio, simulado</dt><dd>" + nf(m.avg_R, 3) + "</dd></dl>" : "") +
    '<p class="note">Semilla ' + m.seed + ": con la misma semilla salen los mismos números.</p>" + fresh(f, "timemachine");
}

function order(f) {
  const o = f.orders && f.orders.data, r = f.risk && f.risk.data;
  if (!o) return "<h2>Orden propuesta</h2>" + empty("Aún no hay orden", "El tamaño sale de tu presupuesto y de la pérdida máxima por operación.", "/trader-budget");
  const rows = (o.orders || []).map((x) => {
    const v = r && (r.results || []).find((y) => y.symbol === x.symbol);
    return '<tr><td class="sym">' + esc(x.symbol) + "</td><td>" + (x.side === "buy" ? "compra" : "venta") + '</td><td class="r num">' + esc(x.qty) + '</td><td class="r num">' + usd(+x.take_profit_limit_price) + '</td><td class="r num">' + usd(+x.stop_loss_stop_price) + '</td><td class="r num">' + (v ? usd(v.max_loss) : "–") + "</td><td>" + (v ? '<span class="verdict ' + esc(v.verdict) + '">' + esc(v.verdict) + "</span>" : '<span class="muted">sin revisar</span>') + "</td></tr>";
  }).join("");
  const reasons = r ? (r.results || []).flatMap((v) => (v.reasons || []).concat(v.warnings || [])) : [];
  return "<h2>Orden propuesta</h2>" + '<p class="sub">' + (o.paper ? "Cuenta paper." : "Cuenta real.") + " Nada se envía desde aquí: solo /trader-broker, con tu «sí».</p>" +
    '<div class="tablewrap" role="region" aria-label="Orden propuesta" tabindex="0"><table><caption class="sr-only">Orden propuesta y veredicto de riesgo</caption><thead><tr><th scope="col">Valor</th><th scope="col">Lado</th><th scope="col" class="r">Acciones</th><th scope="col" class="r">Objetivo</th><th scope="col" class="r">Stop</th><th scope="col" class="r">Pérdida máx.</th><th scope="col">Riesgo</th></tr></thead><tbody>' + rows + "</tbody></table></div>" +
    (reasons.length ? '<ul class="plain">' + reasons.map((x) => "<li>" + esc(x) + "</li>").join("") + "</ul>" : "") +
    (r ? '<p class="note num">Caja tras las órdenes aprobadas: ' + usd(r.cash_after) + (r.today ? " · hoy: " + r.today.orders_placed + " órdenes, " + usd(r.today.loss_at_risk, 0) + " en riesgo" : "") + "</p>" : "") + fresh(f, "orders") + fresh(f, "risk");
}

function watch(f) {
  const w = f.watchlist && f.watchlist.data;
  if (!w) return "<h2>Watchlist</h2>" + empty("Sin scan todavía", "Busca setups en miles de gráficos.", "/trader-scanner");
  const hits = w.hits || [];
  const rows = hits.slice(0, 40).map((h) => '<tr><td class="sym">' + esc(h.symbol) + "</td><td>" + esc((h.setups || []).join(", ")) + '</td><td class="r num">' + usd(h.price) + '</td><td class="r num">' + (h.rsi != null ? nf(h.rsi, 1) : "–") + '</td><td class="r num">' + (h.volume != null ? nf(h.volume, 0) : "–") + "</td></tr>").join("");
  return "<h2>Watchlist</h2>" + '<p class="sub num">' + (w.mode === "daily" ? "Scan diario" : "Scan de apertura") + (w.as_of ? ", " + esc(w.as_of) : "") + ": " + nf(w.scanned, 0) + " gráficos revisados de " + nf(w.universe, 0) + ", " + hits.length + " con setup. Primero los más negociados." + (hits.length > 40 ? " Se muestran 40." : "") + "</p>" +
    (hits.length ? '<div class="tablewrap" role="region" aria-label="Watchlist" tabindex="0"><table><caption class="sr-only">Valores con setup</caption><thead><tr><th scope="col">Valor</th><th scope="col">Setup</th><th scope="col" class="r">Precio</th><th scope="col" class="r">RSI</th><th scope="col" class="r">Volumen</th></tr></thead><tbody>' + rows + "</tbody></table></div>" : empty("Ningún setup", "Ningún gráfico cumplió un setup en este scan.")) + fresh(f, "watchlist");
}

function alerts(f) {
  const a = f.alerts && f.alerts.data, s = f.alerts_state && f.alerts_state.data;
  if (!a || !(a.rules || []).length) return "<h2>Alertas</h2>" + empty("Sin alertas armadas", "Se arman desde el plan: stop, objetivo y cierre.", "alerts.py add --from-plan");
  const fired = new Set(((s && s.fired) || []).map((x) => (typeof x === "string" ? x : x.id)));
  const rows = a.rules.map((r) => '<tr><td class="sym">' + esc(r.symbol) + "</td><td>" + esc(r.note || r.label || r.type) + '</td><td class="r num">' + (r.price != null ? usd(r.price) : esc(r.at || "–")) + "</td><td>" + (fired.has(r.id) ? "sonó" : "armada") + "</td></tr>").join("");
  return "<h2>Alertas</h2>" + '<div class="tablewrap" role="region" aria-label="Alertas" tabindex="0"><table><caption class="sr-only">Alertas armadas</caption><thead><tr><th scope="col">Valor</th><th scope="col">Regla</th><th scope="col" class="r">Nivel</th><th scope="col">Estado</th></tr></thead><tbody>' + rows + "</tbody></table></div>" + fresh(f, "alerts");
}

// ---- page
const NAV_LOCAL = [["flujo", "Flujo"], ["operacion", "Operación"], ["orden", "Orden"], ["watchlist", "Watchlist"], ["alertas", "Alertas"], ["limites", "Límites"]];
const navItems = (f) => (fwd(f) ? [] : f.journal ? [NAV_LOCAL[0], ["test", "Test de reglas"]].concat(NAV_LOCAL.slice(1)) : NAV_LOCAL);

function page(f, now) {
  if (fwd(f)) return forward(f, now, false);
  return flow(f, now) + (f.journal ? '<section id="test">' + forward(f, now, true) + "</section>" : "") +
    '<section id="operacion"><div class="cols"><div>' + trade(f) + "</div><div>" + odds(f) + "</div></div></section>" +
    '<section id="orden">' + order(f) + '</section><section id="watchlist">' + watch(f) + '</section><section id="alertas">' + alerts(f) + '</section><section id="limites"><h2>Límites</h2>' + limitsTable(f) + "</section>";
}

let active = "";
function spy() {
  let cur = "";
  for (const el of document.querySelectorAll("main section[id]")) if (el.getBoundingClientRect().top <= 140) cur = el.id;
  if (!cur) { const first = document.querySelector("main section[id]"); cur = first ? first.id : ""; }
  active = cur;
  document.querySelectorAll("#nav a").forEach((a) => a.setAttribute("aria-current", String(a.dataset.to === cur)));
}

let lastLive = "", okAt = 0;
function announce(msg) { if (msg !== lastLive) { $("#live").textContent = msg; lastLive = msg; } }

function chrome(f, now) {
  const cfg = f.config && f.config.data, hb = f.heartbeat, stale = hb && now - hb.mtime > maxAge();
  $("#mode").innerHTML = cfg ? 'Cuenta <b class="' + (cfg.paper ? "paper" : "live") + '">' + (cfg.paper ? "paper" : "REAL") + "</b>" : "";
  $("#vigia").innerHTML = hb ? "Vigía: <b class=\"" + (stale ? "bad" : "ok") + '">' + (stale ? "sin respuesta" : "activo") + "</b>, <time data-m=\"" + hb.mtime + '"></time>' : "";
  const tab = fwd(f) ? (TABS.find(([k]) => k === location.hash.slice(1)) || TABS[0])[1] : "Panel";
  document.title = (stale ? "Vigía caído · " : "") + tab + " · dawsontradingbot";
  $("#foot").textContent = "Solo lectura. Lee " + S.dir + " cada 4 s. Herramienta de prueba, no es asesoramiento financiero.";
  announce(stale ? "El vigía no responde" : "");
}

function render() {
  if (!S) return;
  const f = {}; for (const k in S.files) f[k] = S.files[k];
  PATHS = S.paths || PATHS;
  document.body.classList.toggle("solo", fwd(f));
  chrome(f, S.server_time);
  patch("#nav", navItems(f).map(([id, t]) => '<a href="#' + id + '" data-to="' + id + '">' + t + "</a>").join(""));
  patch("#app", page(f, S.server_time));
  stamp(S.server_time);
  spy();
}

const warnConn = (html) => { $("#conn").hidden = false; $("#conn").innerHTML = '<span role="alert">' + html + '</span><button type="button" class="plain" id="retry">Reintentar</button>'; };
async function tick() {
  try {
    const res = await fetch("/api/state", { cache: "no-store" });
    if (!res.ok) throw new Error(res.status);
    S = await res.json(); okAt = Date.now();
  } catch (err) {
    warnConn("<b>Sin conexión con el panel.</b>" + (okAt ? " Último dato bueno: hace " + Math.round((Date.now() - okAt) / 1000) + " s." : ""));
    announce("Sin conexión con el panel");
    return;
  }
  try { render(); $("#conn").hidden = true; } catch (err) { console.error(err); warnConn("<b>No se pudo dibujar la página.</b> " + esc(err.message)); }
}

// ---- tabs, filters, rows
function setTab(v, focus) {
  if (S && fwd(S.files)) location.hash = v; else etab = v;
  render();   // synchronous: the hash is already set, and focus must land on the repainted tab
  if (focus) { const t = $('[data-tab="' + v + '"]'); if (t) t.focus(); }
}
$("#app").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-f]"); if (b) { flt[b.dataset.f] = b.dataset.v; render(); return; }
  const t = e.target.closest("button[data-tab]"); if (t) setTab(t.dataset.tab, false);
});
$("#app").addEventListener("keydown", (e) => {
  const t = e.target.closest && e.target.closest("[role=tab]"); if (!t) return;
  const keys = TABS.map(([k]) => k), i = keys.indexOf(t.dataset.tab);
  const n = { ArrowRight: (i + 1) % keys.length, ArrowLeft: (i + keys.length - 1) % keys.length, Home: 0, End: keys.length - 1 }[e.key];
  if (n != null) { e.preventDefault(); setTab(keys[n], true); }
});
$("#app").addEventListener("toggle", (e) => { const id = e.target.dataset && e.target.dataset.id; if (id) e.target.open ? openRows.add(id) : openRows.delete(id); }, true);
$("#conn").addEventListener("click", (e) => { if (e.target.id === "retry") tick(); });
addEventListener("hashchange", () => { render(); });
addEventListener("scroll", () => requestAnimationFrame(spy), { passive: true });
let rz; addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => { setHeader(); render(); }, 150); });
const setHeader = () => document.documentElement.style.setProperty("--hh", $("#top").offsetHeight + "px");

// The logo is a link home: back to the first tab and the top of the page.
$("#brand").addEventListener("click", (e) => {
  e.preventDefault();
  if (location.hash) history.replaceState(null, "", location.pathname);
  etab = "hoy"; render();
  scrollTo({ top: 0, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
});

// ---- command palette (navigation and filters only)
const pal = $("#palette"), palQ = $("#pal-q"), palList = $("#pal-list");
let palItems = [], palAt = 0;
const norm = (s) => s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
function commands() {
  if (!S) return [];
  const f = S.files;
  if (fwd(f)) {
    const syms = [...new Set(((f.journal && f.journal.data) || []).map((r) => r.symbol))].sort();
    return TABS.map(([k, t]) => ({ t: "Ir a " + t, run: () => setTab(k, false) }))
      .concat([{ t: "Historial: todos los valores", run: () => { flt.sym = "all"; setTab("historial", false); } }])
      .concat(syms.map((s) => ({ t: "Historial: solo " + s, run: () => { flt.sym = s; setTab("historial", false); } })));
  }
  return navItems(f).map(([id, t]) => ({ t: "Ir a " + t, run: () => { const el = document.getElementById(id); if (el) el.scrollIntoView(); } }));
}
function palDraw() {
  const q = norm(palQ.value.trim());
  palItems = commands().filter((c) => norm(c.t).includes(q));
  palAt = Math.min(palAt, Math.max(0, palItems.length - 1));
  palList.innerHTML = palItems.length ? palItems.map((c, i) => '<li role="option" id="pal-' + i + '" aria-selected="' + (i === palAt) + '" data-i="' + i + '">' + esc(c.t) + "</li>").join("") : '<li class="pal-empty" role="presentation">Nada coincide</li>';
  palQ.setAttribute("aria-activedescendant", palItems.length ? "pal-" + palAt : "");
}
function palOpen() { palQ.value = ""; palAt = 0; palDraw(); pal.showModal(); palQ.focus(); }
function palRun(i) { const c = palItems[i]; if (!c) return; pal.close(); c.run(); }
$("#palette-open").addEventListener("click", palOpen);
$("#kbd").textContent = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘K" : "Ctrl K";
addEventListener("keydown", (e) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); pal.open ? pal.close() : palOpen(); } });
palQ.addEventListener("input", () => { palAt = 0; palDraw(); });
palQ.addEventListener("keydown", (e) => {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); if (palItems.length) { palAt = (palAt + (e.key === "ArrowDown" ? 1 : palItems.length - 1)) % palItems.length; palDraw(); const o = $("#pal-" + palAt); if (o) o.scrollIntoView({ block: "nearest" }); } }
  else if (e.key === "Enter") { e.preventDefault(); palRun(palAt); }
});
palList.addEventListener("click", (e) => { const li = e.target.closest("li[data-i]"); if (li) palRun(+li.dataset.i); });
pal.addEventListener("click", (e) => { if (e.target === pal) pal.close(); });   // click on the backdrop

// A hidden tab polls once a minute: the page title still flags a dead watcher, but it stops pulling the whole journal every 4 s.
const loop = () => tick().finally(() => setTimeout(loop, document.hidden ? 60000 : 4000));
document.addEventListener("visibilitychange", () => { if (!document.hidden) tick(); });
setHeader(); loop();
