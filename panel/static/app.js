const $ = (s) => document.querySelector(s);
const esc = (x) => String(x ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nf = (n, d = 2) => (n == null || isNaN(n)) ? "–" : Number(n).toLocaleString("es-ES", { minimumFractionDigits: d, maximumFractionDigits: d });
const usd = (n, d = 2) => n == null ? "–" : nf(n, d) + " $";
const pct = (p, d = 1) => p == null ? "–" : nf(p * 100, d) + " %";
const ago = (m, now) => { const s = Math.max(0, Math.round(now - m)); return s < 90 ? "hace " + s + " s" : s < 5400 ? "hace " + Math.round(s / 60) + " min" : s < 129600 ? "hace " + Math.round(s / 3600) + " h" : "hace " + Math.round(s / 86400) + " d"; };
const cmd = (c) => "<code>" + esc(c) + "</code>";
const empty = (msg, c) => '<p class="empty">' + msg + (c ? " Ejecuta " + cmd(c) + "." : "") + "</p>";

const fwd = (f) => !!(f.journal && !f.entry && !f.plan);   // on the server: only the runner's journal exists

function nav(f, now) {
  if (fwd(f)) return "";   // the server view has its own tabs
  const w = f.watchlist, e = f.entry, p = f.plan, t = f.timemachine, o = f.orders, r = f.risk, b = f.broker, n = f.news, a = f.alerts;
  const item = (to, label, file, detail, bad) => '<a href="#' + to + '" data-to="' + to + '" class="' + (bad ? "bad" : file ? "done" : "") + '"><span class="mk"></span><span class="t">' + label + '</span><span class="d">' + (file ? esc(detail) + " · " + ago(file.mtime, now) : "sin ejecutar") + "</span></a>";
  const hits = w && w.data.hits ? w.data.hits.length : 0;
  const st = { triggered: "activada", waiting: "en espera", expired: "caducada" };
  return "<h3>Flujo</h3>" +
    item("watchlist", "Scanner", w, hits + " setups") + item("watchlist", "Noticias", n, "revisadas") +
    item("operacion", "Entrada", e, e && (e.data.symbol + " " + (st[e.data.status] || e.data.status))) + item("operacion", "Salida", p, p && (p.data.symbol + " stop " + p.data.stop)) +
    item("operacion", "Time Machine", t, t && t.data.plan.symbol) + item("orden", "Tamaño", o, o && ((o.data.orders || []).length + " orden")) +
    item("orden", "Riesgo", r, r && (r.data.pass + " pasa, " + r.data.block + " bloqueada"), r && r.data.block > 0) + item("orden", "Broker", b, "registro") +
    item("alertas", "Alertas", a, a && ((a.data.rules || []).length + " reglas")) +
    "<h3>Referencia</h3>" + item("limites", "Límites", f.config, "config.json");
}

let active = "";
function spy() {
  let cur = "";
  for (const el of document.querySelectorAll("main section[id]")) if (el.getBoundingClientRect().top <= 140) cur = el.id;
  if (!cur) { const first = document.querySelector("main section[id]"); cur = first ? first.id : ""; }
  active = cur;
  document.querySelectorAll("#nav a").forEach((a) => a.setAttribute("aria-current", String(a.dataset.to === cur)));
}

// ---- forward test: Hoy / Historial / Reglas (plain Spanish, Madrid time)
const TABS = [["hoy", "Hoy"], ["historial", "Historial"], ["reglas", "Reglas"]];
const flt = { sym: "all", kind: "all", period: "all" };
const openRows = new Set();
const FWD_GOAL = 10;

function etDate(day, hhmm) {            // a New York wall-clock time -> the real instant
  const [y, m, d] = day.split("-").map(Number), [h, mi] = hhmm.split(":").map(Number), want = Date.UTC(y, m - 1, d, h, mi);
  const f = new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", hourCycle: "h23", year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "numeric" });
  let t = want;
  for (let i = 0; i < 2; i++) { const p = Object.fromEntries(f.formatToParts(new Date(t)).map((x) => [x.type, x.value])); t -= Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute) - want; }
  return new Date(t);
}
const madrid = (day, hhmm) => (hhmm ? etDate(day, hhmm).toLocaleTimeString("es-ES", { timeZone: "Europe/Madrid", hour: "2-digit", minute: "2-digit" }) : "–");
const longDay = (iso) => new Date(iso + "T12:00:00Z").toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" });
const sg = (n, d = 2) => (n == null ? "–" : (n > 0 ? "+" : n < 0 ? "-" : "") + nf(Math.abs(n), d));
const OUT = { target: "Objetivo alcanzado", stop: "Saltó el stop", close: "Cerrada al final de la sesión", no_data: "Sin datos para cerrarla" };
const STATUS = { open: "Abierta", settled: "Liquidada", blocked: "Bloqueada", no_trade: "Sin señal" };

function symbolLine(sym, row, w, today) {   // -> [headline, detail, right-hand figure]
  if (row) {
    if (row.status === "open") return ["Dentro desde las " + madrid(row.date, row.entry_time) + " a " + usd(row.entry), "Stop " + usd(row.stop) + " · Objetivo " + usd(row.target) + " · " + row.shares + " acciones", "Abierta"];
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

function headline(w, hb, now) {
  const stale = hb && now - hb.mtime > 600;
  const warn = stale ? '<p class="alert" role="alert"><b>El vigía no responde</b> desde ' + ago(hb.mtime, now) + ". Si no vuelve solo, hay que reiniciar la app en Coolify.</p>" : "";
  if (!w) return warn + "<h2>Esperando al vigía</h2><p class=\"sub\">Todavía no ha publicado su primer estado.</p>";
  const d = w.date, from = madrid(d, w.entries_from), until = madrid(d, w.entries_until);
  const M = {
    closed: ["Mercado cerrado", (w.closed_reason === "weekend" ? "Es fin de semana." : w.closed_reason ? "Hoy es festivo en la bolsa de EE. UU." : "") + (w.next_open ? " Próxima sesión: " + longDay(w.next_open.slice(0, 10)) + ", abre a las " + madrid(w.next_open.slice(0, 10), w.next_open.slice(11)) + " (Madrid)." : "")],
    "pre-open": ["El mercado abre hoy a las " + madrid(d, w.opens) + " (Madrid)", "Las entradas se vigilan de " + from + " a " + until + " (Madrid), cuando ya hay rango de apertura."],
    forming: ["Se está formando el rango de apertura", "Los primeros 15 minutos fijan el máximo y el mínimo de cada valor. A las " + from + " (Madrid) empieza la vigilancia."],
    watching: ["Vigilando " + Object.keys(w.symbols || {}).length + " valores", "Hay entrada si una vela de 5 minutos cierra por encima del máximo del rango. Entradas hasta las " + until + " (Madrid)."],
    cutoff: ["Ya no se aceptan entradas nuevas hoy", "Las operaciones abiertas se cierran a las " + madrid(d, "15:55") + " (Madrid), antes del cierre."],
    "after-close": ["Sesión terminada", "Las operaciones abiertas se liquidan con las velas reales a los pocos minutos del cierre."],
  }[w.phase] || ["", ""];
  return warn + "<h2>" + esc(M[0]) + "</h2>" + (M[1] ? '<p class="sub">' + esc(M[1]) + "</p>" : "");
}

function progress(rows) {
  const dates = [...new Set(rows.map((r) => r.date))], full = dates.filter((d) => !rows.some((r) => r.date === d && r.status === "open")).length;
  const done = rows.filter((r) => r.status === "settled" && r.R != null);
  const tm = done.filter((r) => r.tm), avg = (a, g) => a.reduce((s, r) => s + g(r), 0) / a.length;
  const verdict = full < FWD_GOAL ? "Todavía es pronto para sacar conclusiones: hacen falta unas " + FWD_GOAL + " sesiones." : tm.length ? "El Time Machine previó objetivo en el " + pct(avg(tm, (r) => r.tm.p_target), 0) + " de las operaciones; en la realidad fue el " + pct(done.filter((r) => r.outcome === "target").length / done.length, 0) + "." : "";
  return '<h3>Progreso del test</h3><progress max="' + FWD_GOAL + '" value="' + Math.min(full, FWD_GOAL) + '" aria-label="Sesiones completas"></progress><p class="note num">' + full + " de " + FWD_GOAL + " sesiones completas · " + done.length + " operaciones liquidadas. " + esc(verdict) + "</p>";
}

function viewToday(f, now) {
  const w = f.watch && f.watch.data, rows = (f.journal && f.journal.data) || [];
  const idle = w && (w.phase === "closed" || w.phase === "pre-open") && rows.length;   // nothing to watch yet: show the last session instead
  const today = idle ? rows.map((r) => r.date).sort().pop() : w && w.date, lastDay = idle ? '<h3 class="day-h">Última sesión: ' + esc(longDay(today)) + "</h3>" : "";
  const syms = w && w.symbols ? Object.keys(w.symbols) : [...new Set(rows.map((r) => r.symbol))];
  const list = (syms.length ? syms : ["TSLA", "NVDA", "ORCL", "GOOGL", "META"]).map((sym) => {
    const [h, d, r] = symbolLine(sym, rows.find((x) => x.date === today && x.symbol === sym), w, today);
    return '<li class="line"><span class="sym">' + esc(sym) + '</span><span class="what"><b>' + esc(h) + "</b>" + (d ? "<span>" + esc(d) + "</span>" : "") + '</span><span class="fig num">' + esc(r) + "</span></li>";
  }).join("");
  const bk = w && w.broker ? (w.broker.ok ? '<p class="note">Alpaca paper conectada' + (w.broker.equity != null ? ", cuenta de " + usd(w.broker.equity, 0) : "") + '. Las órdenes se envían solas a la cuenta de prueba.</p>' : '<p class="alert" role="alert"><b>Alpaca paper desactivada:</b> ' + esc(w.broker.error) + ". Se sigue anotando solo en simulado.</p>") : "";
  return headline(w, f.heartbeat, now) + bk + lastDay + '<ul class="rows">' + list + "</ul>" + progress(rows);
}

const ST = { filled: "ejecutada", accepted: "aceptada", new: "aceptada", pending_new: "aceptada", partially_filled: "ejecutada en parte", canceled: "cancelada", rejected: "rechazada", expired: "caducada" };
const EXIT = { target: "objetivo", stop: "stop", close: "cierre a la hora límite" };
function brokerRows(b) {
  if (!b) return "";
  if (b.error && !b.id) return "<dt>Alpaca paper</dt><dd>No se envió la orden: " + esc(b.error) + "</dd>";
  const k = (t, v) => "<dt>" + t + "</dt><dd>" + v + "</dd>";
  return k("Alpaca paper", "orden " + esc(ST[b.status] || b.status || "enviada") + (b.last_error ? ' <span class="note">(' + esc(b.last_error) + ")</span>" : "")) +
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
    det = "<dl class=\"num\"><dt>Por qué entró</dt><dd>La vela de las " + esc(r.entry_time) + " ET cerró en " + usd(r.entry) + (orr ? ", por encima del máximo del rango de apertura (" + usd(orr.high) + ")." : ".") + "</dd>" +
      "<dt>Plan</dt><dd>Stop " + usd(r.stop) + " (mitad del rango) · objetivo " + usd(r.target) + " (2 veces el riesgo) · " + r.shares + " acciones · pérdida máx. " + usd(r.max_loss) + "</dd>" +
      (tm ? "<dt>Time Machine</dt><dd>" + pct(tm.p_target, 0) + " objetivo primero, " + pct(tm.p_stop, 0) + " stop primero, " + pct(tm.p_neither, 0) + " ninguno (" + nf(tm.replays, 0) + " simulaciones con las últimas " + tm.pool_sessions + " sesiones)</dd>" : "") +
      (h ? "<dt>Mismo patrón en el pasado</dt><dd>" + h.triggered + " veces en " + h.sessions + " sesiones; R medio " + sg(h.avg_R, 3) + "</dd>" : "") +
      (r.R != null ? "<dt>Cómo acabó</dt><dd>" + esc(OUT[r.outcome] || "") + ", salida a " + usd(r.exit_price) + "</dd>" : "") + brokerRows(r.broker) + "</dl>";
  } else det = "<p class=\"note\">" + esc(r.reason || "") + "</p>";
  return '<details class="line" data-id="' + esc(id) + '"' + (openRows.has(id) ? " open" : "") + '><summary><span class="sym">' + esc(r.symbol) + '<span class="day num">' + esc(r.date.slice(5).replace("-", "/")) + '</span></span><span class="what"><b>' + esc(head) + "</b>" + (sub ? "<span>" + sub + "</span>" : "") + '</span><span class="fig num">' + esc(fig) + "</span></summary>" + det + "</details>";
}

function seg(label, key, opts) {
  return '<div class="seg" role="group" aria-label="' + label + '">' + opts.map(([v, t]) => '<button type="button" data-f="' + key + '" data-v="' + v + '" aria-pressed="' + (flt[key] === v) + '">' + esc(t) + "</button>").join("") + "</div>";
}

function viewHistory(f) {
  const all = (f.journal && f.journal.data) || [];
  if (!all.length) return "<h2>Historial</h2>" + empty("Todavía no hay operaciones. Cada sesión aparecerá aquí, también las que acaban sin señal.");
  const syms = [...new Set(all.map((r) => r.symbol))].sort(), last = [...new Set(all.map((r) => r.date))].sort().slice(-7);
  const rows = all.filter((r) => (flt.sym === "all" || r.symbol === flt.sym) && (flt.kind === "all" || (flt.kind === "trade" ? r.entry != null : r.entry == null)) && (flt.period === "all" || last.includes(r.date)))
    .sort((a, b) => (a.date + a.symbol < b.date + b.symbol ? 1 : -1));
  const done = rows.filter((r) => r.status === "settled" && r.R != null), cnt = (o) => done.filter((r) => r.outcome === o).length;
  let cum = 0; const pts = done.slice().reverse().map((r) => (cum += r.R));
  const W = 560, H = 110, lo = Math.min(0, ...pts), hi = Math.max(0, ...pts), y = (v) => H - 8 - ((v - lo) / (hi - lo || 1)) * (H - 16);
  const curve = pts.length > 1 ? '<svg viewBox="0 0 ' + W + " " + H + '" width="100%" style="overflow:visible" role="img" aria-label="Ganancia acumulada en R: ' + nf(cum) + " tras " + pts.length + ' operaciones"><line x1="0" x2="' + W + '" y1="' + y(0) + '" y2="' + y(0) + '" stroke="var(--line)"/><polyline fill="none" stroke="var(--accent)" stroke-width="2" points="' + pts.map((v, i) => (6 + (i * (W - 12)) / (pts.length - 1)) + "," + y(v)).join(" ") + '"/></svg>' : "";
  const both = done.filter((r) => r.broker && r.broker.R != null), av = (g) => both.reduce((s, r) => s + g(r), 0) / both.length;
  const bro = both.length ? "<h3>Simulado frente a Alpaca paper</h3><dl class=\"num\"><dt>Operaciones con orden real</dt><dd>" + both.length + "</dd><dt>R medio: simulado / real</dt><dd>" + sg(av((r) => r.R), 2) + " / " + sg(av((r) => r.broker.R), 2) + "</dd><dt>Resultado: simulado / real</dt><dd>" + sg(both.reduce((s, r) => s + r.pnl, 0)) + " $ / " + sg(both.reduce((s, r) => s + r.broker.pnl, 0)) + " $</dd><dt>Deslizamiento medio de entrada</dt><dd>" + sg(av((r) => r.broker.slippage || 0), 3) + " $</dd></dl>" : "";
  const sum = done.length ? "<dl class=\"num\"><dt>Operaciones liquidadas</dt><dd>" + done.length + "</dd><dt>Objetivo / stop / cierre</dt><dd>" + cnt("target") + " / " + cnt("stop") + " / " + cnt("close") + "</dd><dt>Resultado acumulado</dt><dd>" + sg(cum) + " R · " + sg(done.reduce((s, r) => s + (r.pnl || 0), 0)) + " $</dd></dl>" : '<p class="note">Aún no hay operaciones liquidadas con estos filtros.</p>';
  return "<h2>Historial</h2>" + '<div class="filters">' + seg("Valor", "sym", [["all", "Todos"]].concat(syms.map((s) => [s, s]))) + seg("Mostrar", "kind", [["all", "Todo"], ["trade", "Operaciones"], ["none", "Sin señal"]]) + seg("Periodo", "period", [["all", "Todo"], ["7", "7 sesiones"]]) + "</div>" +
    '<div class="cols"><div>' + sum + bro + (done.length ? '<p class="note">1 R es lo que se arriesgaba en cada operación (la distancia hasta el stop). Simulado, sin comisiones ni deslizamiento.</p>' : "") + "</div>" + (curve ? "<div>" + curve + "</div>" : "") + "</div>" +
    '<ul class="rows">' + (rows.map(rowHtml).join("") || '<li class="line"><span class="what"><b>Nada con estos filtros</b></span></li>') + "</ul>";
}

function viewRules(f, now) {
  const w = f.watch && f.watch.data, c = f.config && f.config.data, d = (w && w.date) || new Date().toISOString().slice(0, 10);
  const t = (hhmm) => madrid(d, hhmm) + " Madrid (" + hhmm + " ET)";
  const steps = [
    "El mercado abre a las " + t("09:30") + ". Los primeros 15 minutos fijan el rango de apertura: su máximo y su mínimo.",
    "De " + t((c && c.no_entries_before) || "09:45") + " a " + t((c && c.no_entries_after) || "15:30") + " se vigila cada valor. Si una vela de 5 minutos cierra por encima del máximo del rango, hay entrada.",
    "El stop se pone a mitad del rango y el objetivo al doble de lo que se arriesga.",
    "El Time Machine simula 10.000 desenlaces del resto del día y se anota su previsión antes de saber el resultado.",
    "Se calcula cuántas acciones caben sin pasar de " + (c ? usd(c.max_loss_per_trade_usd, 0) : "la pérdida máxima") + " de pérdida y el control de riesgo da PASS o BLOCK.",
    "A las " + t((c && c.flat_by) || "15:55") + " se da por cerrada la operación; unos minutos después se liquida con las velas reales y se compara con la previsión.",
  ];
  const G = [["Rango de apertura", "Máximo y mínimo de los primeros 15 minutos de la sesión."], ["Rotura", "Una vela de 5 minutos que cierra por encima del máximo del rango."], ["Stop", "Precio al que se abandona la operación para limitar la pérdida."], ["Objetivo", "Precio al que se recoge el beneficio: el doble del riesgo."], ["R", "Unidad de medida: 1 R es lo arriesgado en la operación. +2 R es haber ganado el doble."], ["Time Machine", "Simulación con velas reales pasadas del mismo valor. Es una estimación, no una predicción."], ["Simulado", "No se envía ninguna orden a ningún bróker y no se cuentan comisiones ni deslizamiento."]];
  const L = c ? [["Presupuesto", usd(c.budget, 0)], ["Pérdida máx. por operación", usd(c.max_loss_per_trade_usd, 0)], ["Pérdida máx. diaria", usd(c.max_daily_loss_usd, 0)], ["Operaciones al día", c.max_trades_per_day], ["Recompensa / riesgo mínimo", nf(c.min_reward_risk, 1)]] : [];
  return "<h2>Cómo funciona</h2><ol class=\"steps\">" + steps.map((x) => "<li>" + esc(x) + "</li>").join("") + "</ol>" +
    "<h3>Palabras que salen en el panel</h3><dl class=\"gloss\">" + G.map(([k, v]) => "<dt>" + k + "</dt><dd>" + v + "</dd>").join("") + "</dl>" +
    (L.length ? "<h3>Límites de riesgo</h3><dl class=\"num\">" + L.map(([k, v]) => "<dt>" + k + "</dt><dd>" + v + "</dd>").join("") + "</dl>" : "") +
    '<p class="note">Herramienta de prueba. No es asesoramiento financiero.</p>';
}

function forward(f, now) {
  const v = TABS.some(([k]) => k === location.hash.slice(1)) ? location.hash.slice(1) : "hoy";
  const tabs = '<nav class="tabs" aria-label="Secciones">' + TABS.map(([k, t]) => '<a href="#' + k + '"' + (k === v ? ' aria-current="page"' : "") + ">" + t + "</a>").join("") + "</nav>";
  return tabs + '<section id="' + v + '">' + (v === "hoy" ? viewToday(f, now) : v === "historial" ? viewHistory(f) : viewRules(f, now)) + "</section>";
}


function trade(f) {
  const e = f.entry && f.entry.data, p = f.plan && f.plan.data;
  if (!e && !p) return "<h2>Operación</h2>" + empty("Todavía no hay entrada ni plan.", "/trader-entry y /trader-exit");
  const x = p || e;
  const st = e ? '<span class="status ' + esc(e.status) + '">' + ({ triggered: "Activada", waiting: "En espera", expired: "Caducada" }[e.status] || esc(e.status)) + "</span>" : "";
  const rows = [];
  const add = (k, v) => v != null && rows.push("<dt>" + k + "</dt><dd>" + v + "</dd>");
  if (e) { add("Setup", esc(e.setup)); add("Rango de apertura", usd(e.opening_range.low) + " – " + usd(e.opening_range.high)); add("Entrada", usd(e.price) + " a las " + esc(e.time) + " ET"); }
  if (p) { add("Stop", usd(p.stop) + " <span style='color:var(--muted)'>(" + esc(p.stop_label) + ")</span>"); add("Objetivo", usd(p.target) + " <span style='color:var(--muted)'>(" + esc(p.target_label) + ")</span>"); add("Riesgo por acción", usd(p.risk_per_share)); add("Recompensa / riesgo", nf(p.reward_risk) + " : 1"); add("Fuera antes de las", esc(p.flat_by) + " ET"); }
  return "<h2>Operación</h2>" + '<div class="lead"><strong>' + esc(x.symbol) + "</strong>" + st + '<span style="color:var(--muted)">' + (x.side === "buy" ? "largo" : "corto") + " · " + esc(x.date) + "</span></div><dl>" + rows.join("") + "</dl>" +
    (e && e.reason ? '<p class="note">' + esc(e.reason) + "</p>" : "");
}

function odds(f) {
  const t = f.timemachine && f.timemachine.data;
  if (!t) return "<h2>Time Machine</h2>" + empty("Sin simulación todavía.", "/trader-timemachine");
  const m = t.mc, h = t.history;
  const seg = [[m.p_target, "var(--seg-target)"], [m.p_stop, "var(--seg-stop)"], [m.p_neither, "var(--seg-none)"]];
  return "<h2>Time Machine</h2>" +
    '<p class="sub">' + nf(m.replays, 0) + " repeticiones del resto de la sesión, con velas de " + esc(t.plan.symbol) + " de las últimas " + m.pool_sessions + " sesiones. Es una simulación, no una predicción.</p>" +
    '<div class="bar" role="img" aria-label="Objetivo ' + pct(m.p_target) + ", stop " + pct(m.p_stop) + ", ninguno " + pct(m.p_neither) + '">' + seg.map(([v, c]) => '<i style="flex:' + Math.max(v, 0.002) + ";background:" + c + '"></i>').join("") + "</div>" +
    '<div class="legend num"><div><b>' + pct(m.p_target) + "</b><span>Objetivo primero</span></div><div><b>" + pct(m.p_stop) + "</b><span>Stop primero</span></div><div><b>" + pct(m.p_neither) + "</b><span>Ninguno al cierre</span></div></div>" +
    (h ? '<dl class="num"><dt>Mismo setup en el histórico</dt><dd>' + h.triggered + " veces en " + h.sessions + " sesiones</dd><dt>Objetivo / stop / cierre</dt><dd>" + h.target + " / " + h.stop + " / " + h.close + "</dd><dt>R medio, histórico</dt><dd>" + nf(h.avg_R, 3) + "</dd><dt>R medio, simulado</dt><dd>" + nf(m.avg_R, 3) + "</dd></dl>" : "") +
    '<p class="note">Semilla ' + m.seed + ": con la misma semilla salen los mismos números.</p>";
}

function order(f) {
  const o = f.orders && f.orders.data, r = f.risk && f.risk.data;
  if (!o) return "<h2>Orden propuesta</h2>" + empty("Aún no hay orden.", "/trader-budget");
  const rows = (o.orders || []).map((x, i) => {
    const v = r && (r.results || []).find((y) => y.symbol === x.symbol);
    return '<tr><td class="sym">' + esc(x.symbol) + "</td><td>" + (x.side === "buy" ? "compra" : "venta") + '</td><td class="r num">' + esc(x.qty) + '</td><td class="r num">' + usd(+x.take_profit_limit_price) + '</td><td class="r num">' + usd(+x.stop_loss_stop_price) + '</td><td class="r num">' + (v ? usd(v.max_loss) : "–") + "</td><td>" + (v ? '<span class="verdict ' + esc(v.verdict) + '">' + esc(v.verdict) + "</span>" : '<span style="color:var(--muted)">sin revisar</span>') + "</td></tr>";
  }).join("");
  const reasons = r ? (r.results || []).flatMap((v) => (v.reasons || []).concat(v.warnings || [])) : [];
  return "<h2>Orden propuesta</h2>" + '<p class="sub">' + (o.paper ? "Cuenta paper." : "Cuenta real.") + " Nada se envía desde aquí: solo /trader-broker, con tu «sí».</p>" +
    '<div class="tablewrap"><table><thead><tr><th>Valor</th><th>Lado</th><th class="r">Acciones</th><th class="r">Objetivo</th><th class="r">Stop</th><th class="r">Pérdida máx.</th><th>Riesgo</th></tr></thead><tbody>' + rows + "</tbody></table></div>" +
    (reasons.length ? '<ul class="plain">' + reasons.map((x) => "<li>" + esc(x) + "</li>").join("") + "</ul>" : "") +
    (r ? '<p class="note num">Caja tras las órdenes aprobadas: ' + usd(r.cash_after) + (r.today ? " · hoy: " + r.today.orders_placed + " órdenes, " + usd(r.today.loss_at_risk, 0) + " en riesgo" : "") + "</p>" : "");
}

function watch(f) {
  const w = f.watchlist && f.watchlist.data;
  if (!w) return "<h2>Watchlist</h2>" + empty("Sin scan todavía.", "/trader-scanner");
  const hits = w.hits || [];
  const rows = hits.slice(0, 40).map((h) => '<tr><td class="sym">' + esc(h.symbol) + "</td><td>" + esc((h.setups || []).join(", ")) + '</td><td class="r num">' + usd(h.price) + '</td><td class="r num">' + (h.rsi != null ? nf(h.rsi, 1) : "–") + '</td><td class="r num">' + (h.volume != null ? nf(h.volume, 0) : "–") + "</td></tr>").join("");
  return "<h2>Watchlist</h2>" + '<p class="sub num">' + (w.mode === "daily" ? "Scan diario" : "Scan de apertura") + (w.as_of ? ", " + esc(w.as_of) : "") + ": " + nf(w.scanned, 0) + " gráficos revisados de " + nf(w.universe, 0) + ", " + hits.length + " con setup. Primero los más negociados." + (hits.length > 40 ? " Se muestran 40." : "") + "</p>" +
    (hits.length ? '<div class="tablewrap"><table><thead><tr><th>Valor</th><th>Setup</th><th class="r">Precio</th><th class="r">RSI</th><th class="r">Volumen</th></tr></thead><tbody>' + rows + "</tbody></table></div>" : empty("Ningún gráfico cumplió un setup."));
}

function alerts(f) {
  const a = f.alerts && f.alerts.data, s = f.alerts_state && f.alerts_state.data;
  if (!a || !(a.rules || []).length) return "<h2>Alertas</h2>" + empty("Sin alertas armadas.", "alerts.py add --from-plan");
  const fired = new Set(((s && s.fired) || []).map((x) => (typeof x === "string" ? x : x.id)));
  const rows = a.rules.map((r) => '<tr><td class="sym">' + esc(r.symbol) + "</td><td>" + esc(r.note || r.label || r.type) + '</td><td class="r num">' + (r.price != null ? usd(r.price) : esc(r.at || "–")) + "</td><td>" + (fired.has(r.id) ? "sonó" : "armada") + "</td></tr>").join("");
  return "<h2>Alertas</h2>" + '<div class="tablewrap"><table><thead><tr><th>Valor</th><th>Regla</th><th class="r">Nivel</th><th>Estado</th></tr></thead><tbody>' + rows + "</tbody></table></div>";
}

function limits(f) {
  const c = f.config && f.config.data;
  if (!c) return "<h2>Límites</h2>" + empty("Sin <code>trader/config.json</code>: se usan los valores por defecto.");
  const L = [["Presupuesto", usd(c.budget, 0)], ["Pérdida máx. por operación", usd(c.max_loss_per_trade_usd, 0)], ["Pérdida máx. diaria", usd(c.max_daily_loss_usd, 0)], ["Operaciones al día", c.max_trades_per_day], ["Entradas", esc(c.no_entries_before) + " – " + esc(c.no_entries_after) + " ET"], ["Cierre obligatorio", esc(c.flat_by) + " ET"], ["Recompensa / riesgo mínimo", nf(c.min_reward_risk, 1)], ["Margen, cortos, opciones", [c.allow_margin, c.allow_short, c.allow_options].every((x) => !x) ? "desactivados" : "revisar config"]];
  return "<h2>Límites</h2>" + "<dl class='num'>" + L.map(([k, v]) => "<dt>" + k + "</dt><dd>" + v + "</dd>").join("") + "</dl>";
}

let last = "", lastNav = "";
async function tick() {
  try {
    const res = await fetch("/api/state", { cache: "no-store" });
    const s = await res.json();
    const f = {}; for (const k in s.files) f[k] = s.files[k];
    const cfg = f.config && f.config.data;
    $("#mode").textContent = cfg ? (cfg.paper ? "paper" : "REAL") : "";
    $("#mode").className = "mode " + (cfg ? (cfg.paper ? "paper" : "live") : "");
    $("#meta").textContent = s.dir + " · actualizado " + new Date().toLocaleTimeString("es-ES");
    const navHtml = nav(f, s.server_time);
    document.body.classList.toggle("solo", fwd(f));
    const html = fwd(f) ? forward(f, s.server_time) :
      (f.journal ? '<section id="test">' + forward(f, s.server_time) + "</section>" : "") + '<section id="operacion"><div class="cols"><div>' + trade(f) + "</div><div>" + odds(f) + "</div></div></section>" +
      '<section id="orden">' + order(f) + '</section><section id="watchlist">' + watch(f) + '</section><section id="alertas">' + alerts(f) + '</section><section id="limites">' + limits(f) + "</section>";
    if (html !== last) { $("#app").innerHTML = html; last = html; }
    if (navHtml !== lastNav) { $("#nav").innerHTML = navHtml; lastNav = navHtml; }
    spy();
  } catch (err) {
    $("#meta").textContent = "sin conexión con el panel";
  }
}
tick(); setInterval(tick, 4000);
addEventListener("scroll", () => requestAnimationFrame(spy), { passive: true });
addEventListener("hashchange", () => { last = ""; tick(); });
$("#app").addEventListener("click", (e) => { const b = e.target.closest("button[data-f]"); if (b) { flt[b.dataset.f] = b.dataset.v; last = ""; tick(); } });
$("#app").addEventListener("toggle", (e) => { const id = e.target.dataset && e.target.dataset.id; if (id) e.target.open ? openRows.add(id) : openRows.delete(id); }, true);
const setHeader = () => document.documentElement.style.setProperty("--hh", document.querySelector("header").offsetHeight + "px");
setHeader(); addEventListener("resize", setHeader);
