# Exception to the code freeze: the bot does what it declares (2026-12-08)

`docs/decision-2026-12-02.md` freezes `forward/` for the 10 sessions. This note records a second exception of the day (after the
60 s cadence, `docs/excepcion-2026-12-08.md`), ordered by the owner by approving a plan ("Fidelidad + ruta nueva") that listed these
changes and chose the 10 000 USD exposure cap. `docs/criterio-test.md` is not edited and the entry rule is not touched.

## What was wrong (evidence: `docs/autopsia-sesiones.md`, 7 December rows)
- The 5 000 USD budget applied to each order alone: up to 17 085 USD held at once.
- The 50 USD loss cap was checked on the planned price: risk at the fill was 54.92 and 51.05 USD, a real loss reached 50.09 and
  NFLX on 7 December lost 50.96 USD. Measured entry slippage is 27 c a share.
- Yahoo revised a bar after the decision (NVDA, 3 December) and the bars each decision saw were not kept.
- A time machine failure was written to `reason` and wiped by the PASS right after, so it left no trace; a size refusal was
  labelled `size: }` (the last line of the skill's JSON).

## What changed (`forward/runner.py`, `forward/test_runner.py`, one expectation in `forward/test_broker.py`)
- `held_usd` + `daily_block(..., held=)`: a new order is blocked when the USD held now (broker positions at today's planned
  entries; the open rows of the journal when the broker does not answer) plus the new order passes `EXPOSURE_CAP` = 10 000 USD.
  The reason reads `risk: exposure: ...`. The broker is asked for `positions` once per candidate order.
- `SLIP` = 0.30 USD a share: after sizing, shares are cut so that `shares * (risk per share + 0.30) <= max_loss_per_trade_usd`;
  `orders.json` is rewritten with the cut quantity, the row keeps the sized quantity in `shares_sized`. When not even one share
  fits, the row is blocked with a `size:` reason. Both constants live in the code because the `config.json` of the volume is
  copied only when missing.
- `days/<date>/<SYM>/bars.json`: the bars (and previous close) the entry rule saw when it triggered.
- `_why`: a refusal is read from the skill's JSON (`size: one share risks ...`), and a time machine failure goes to `tm_error`.
- Nothing else: no change to the entry, stop, target, symbols, `config.json`, `trader-*` or the flat-by close.

## What it does to the test
- The code fingerprint in `row.run.code` goes from `2b386a9c14e6` to `2c649e091020`. Reports keep the groups separable.
- The exposure cap and the slippage margin change which trades are sent and their size, so results before and after are not
  pooled for criterion 2. Rows from the new code can show `shares_sized` greater than `shares`.
- Criterion 3 (calibration of `p_target`) is untouched: the time machine still only informs.
