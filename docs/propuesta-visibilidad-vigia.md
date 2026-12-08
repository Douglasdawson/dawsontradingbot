# Proposal: three facts the runner does not persist (nothing is built until the owner orders it)

Written on 2026-12-08 while adding the Marcador tab to the panel. The panel can now show everything the runner already writes
(`journal.jsonl`, `watch.json`, `heartbeat.json`, `coverage.json`, `config.effective.json`). Three facts that matter for the
test are not in any file, so the panel says so instead of guessing. Each one needs a change in `forward/`, which is frozen
(`docs/decision-2026-12-02.md`), so this is a proposal, not a plan item.

## What any change in `forward/` does to the scoreboard
`code_fingerprint()` hashes `forward/*.py`, the skill files and `entry.py`. Any edit below changes `row.run.code`, so the
Marcador starts a new block for the sessions after it. Criterion 2 is never pooled across blocks
(`docs/excepcion-2026-12-08-fidelidad.md`). The panel and `tools/` are not part of the hash.

## 1. Positions held overnight (criterion 1 and an immediate stop)
- Today: the criterion needs "0 positions held overnight" and one is an immediate stop, but no file records it.
  `watch.json` carries `broker.leftover` for about one pass (60 s) and the Telegram morning message is the only trace.
- Proposal: when the closing sweep finds positions, append one line to a small `sweeps.jsonl` (date, time, symbols and
  quantities, closed or not, error text). One line per session even when nothing was left, so "none" is also a record.
- Panel: the row "Posición abierta pasada la noche" of the Marcador goes from "not verifiable" to a word with the date.
- Cost: about 10 lines in the runner and one test. Risk: none for the entry rule.

## 2. Exit time of a trade
- Today: `settle()` returns outcome, price, R and pnl; `reconcile()` reads the fill price but not `filled_at`.
  `settled_at` is the pass that settled the row (after 16:05 ET), not the exit.
- Proposal: store `exit_time` (ET, from the simulated bar that touched the stop or target) and `broker.exit_at` (the leg's
  `filled_at`). With them the autopsy can replay the exposure cap exactly (it had to use a pessimistic bound on 2026-12-08).
- Panel: "Cerrada a las HH:MM" in the row detail and a duration.
- Cost: a few lines in `settle()` and `broker.reconcile()`.

## 3. Live price and open P&L of an open position
- Today: once a symbol has a journal row the runner stops evaluating it, so `watch.json` says only `open`.
  `broker.positions()` returns symbol and quantity and is not persisted. In the panel an open trade is "Abierta" and nothing more.
- Proposal: each pass, for symbols with an open row, write `last` (close of the last 5-minute bar) and the distance to stop
  and target into `watch.json`, from the bars the runner already fetches for the watchlist (one more chart request per open
  symbol at most, 5 as a cap by `max_trades_per_day`).
- Panel: "Dentro, 0,6 % por encima de la entrada, a 1,2 $ del stop" in Hoy. Honest label: last closed bar, not a live tick.
- Cost: the largest of the three (an extra Yahoo request per open symbol per pass), so the one to decide last.

## Not proposed
- The `shadow/` comparison (Yahoo against IEX and SIP) and the alert history stay in Telegram: nobody needs them in the panel yet.
- A moving average of coverage or any chart of it: the per-session figure and the two thresholds answer the question.
