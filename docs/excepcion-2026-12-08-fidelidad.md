# Exception to the code freeze: the bot does what it declares (2026-12-08)

`docs/decision-2026-12-02.md` freezes `forward/` for the 10 sessions. This note records a second exception of the day (after the
60 s cadence, `docs/excepcion-2026-12-08.md`), ordered by the owner by approving a plan ("Fidelidad + ruta nueva") that listed these
changes. The plan left the exposure cap (5 000 or 10 000 USD) as the owner's decision and recommended 10 000; it was approved
without a choice between them, so 10 000 USD (10 % of the capital) was the recommendation taken as the default. The owner then
asked for the rule in percentages and for the bot's budget to follow the account's capital always (option A: the same dollars
as today at the current capital, expressed as percentages); that is the "capital" section below. `docs/criterio-test.md` is not edited and the entry rule is not touched.

## What was wrong (evidence: `docs/autopsia-sesiones.md`, 7 December rows)
- The 5 000 USD budget applied to each order alone: up to 17 085 USD held at once.
- The 50 USD loss cap was checked on the planned price: risk at the fill was 54.92 and 51.05 USD, a real loss reached 50.09 and
  NFLX on 7 December lost 50.96 USD (this one is from the journal; the autopsy covers 2 to 4 December). Measured entry slippage is 27 c a share.
- Yahoo revised a bar after the decision (NVDA, 3 December) and the bars each decision saw were not kept.
- A time machine failure was written to `reason` and wiped by the PASS right after, so it left no trace; a size refusal was
  labelled `size: }` (the last line of the skill's JSON).

## What changed (`forward/runner.py`, `forward/test_runner.py`, one expectation in `forward/test_broker.py`)
- `held_usd` + `daily_block(..., held=)`: a new order is blocked when the USD held now (broker positions at today's planned
  entries; the open rows of the journal when the broker does not answer) plus the new order passes `EXPOSURE_PCT` = 10 % of the
  capital. The reason reads `risk: exposure: ...`. The broker is asked for `positions` once per candidate order.
- **Capital** (owner's order: "alinear el presupuesto del bot con el capital de la cuenta, siempre", option A): the bot no longer
  sizes from the fixed `budget` 5 000 USD of `config.json` while the account holds about 100 000 USD. Each pass reads the account's
  equity (`broker.check()`), and `effective_config` writes `config.effective.json` in the volume: the base config with `budget` =
  equity and every dollar limit derived from it by the percentages in `forward/runner.py`: `RISK_PCT` 0.05 (loss per trade),
  `DAY_LOSS_PCT` 0.25, `POSITION_PCT` 3.75, `ORDER_PCT` 4.0, `EXPOSURE_PCT` 10. At 100 000 USD they are the old 50, 250,
  3 750, 4 000 USD, so the behaviour is the same today and scales with the capital from now on. The `trader-*` skills read that
  file unchanged. Each journal row records `capital` (the equity it was sized on). The dollar keys of `config.json` (`budget`,
  `max_*_usd`) now apply only when there is no broker (simulation only); the counts (`max_trades_per_day`, 5) and the windows
  are still read from it. If the broker is on but gives no equity in a pass, there are no new entries in that pass (it never
  sizes with the file's 5 000 USD); orders are not lost, the trigger is found on the next pass.
- `SLIP` stays a flat 0.30 USD a share (a price, not a percentage of the capital).
- `SLIP` = 0.30 USD a share: after sizing, shares are cut so that `shares * (risk per share + 0.30) <= max_loss_per_trade_usd`;
  `orders.json` is rewritten with the cut quantity, the row keeps the sized quantity in `shares_sized`. When not even one share
  fits, the row is blocked with a `size:` reason. The constants live in the code because the `config.json` of the volume is
  copied only when missing.
- `days/<date>/<SYM>/bars.json`: the bars (and previous close) the entry rule saw when it triggered.
- `_why`: a refusal is read from the skill's JSON (`size: one share risks ...`), and a time machine failure goes to `tm_error`.
- Nothing else: no change to the entry, stop, target, symbols, `config.json`, `trader-*` or the flat-by close.

## What the cap and the margin would have done to the 17 real trades (2 to 7 December)
The journal has no exit time, so the exact replay is not possible. Pessimistic bound (no position leaves before the close):
- 10 000 USD cap (10 % of 100 000): up to 7 of 17 trades blocked (TSLA and ORCL on the 2nd, AMD and ORCL on the 3rd, AMD, NVDA and ORCL on the 7th).
  The two blocked on the 3rd made 181.44 of that day's 197.40 USD. Real exits earlier than the close free capital, so the true
  number is between 0 and 7; the ORCL and AMD entries of the 3rd depend on whether TSLA and the others had already left.
- 5 000 USD cap: up to 13 of 17 blocked (about one position at a time).
- A blocked row is final for that symbol and day: if the cap is full when a symbol triggers, it never trades that day.
- Margin of 0.30 USD: 6 of 17 trades would have been cut (ORCL 34 to 31 and 35 to 32, NVDA 22 to 19 and 25 to 21, NFLX 63 to 51,
  ORCL 34 to 28). The flat 0.30 USD does not scale with the price (measured slippage went from 0.13 on NFLX to 0.97 on COST), so
  it will still be exceeded on thin, expensive names.
- Consequence for the test: fewer, smaller trades per session, so reaching the ~25 to 30 effective trades of
  `docs/criterio-test.md` takes more sessions.

## What it does to the test
- The code fingerprint in `row.run.code` goes from `6ce8b4a2499b` (sessions since 5 December; the interim `2b386a9c14e6` of the cadence fix never ran a session) to
  `d5a177c08cd8` (first session: 8 December, shipped the same morning, before the open). Reports keep the groups separable.
- The exposure cap and the slippage margin change which trades are sent and their size, so results before and after are not
  pooled for criterion 2. Rows from the new code can show `shares_sized` greater than `shares`.
- Criterion 3 (calibration of `p_target`) is untouched: the time machine still only informs.
