# Exception to the code freeze: the bot does what it declares (2026-12-08)

`docs/decision-2026-12-02.md` freezes `forward/` for the 10 sessions. This note records a second exception of the day (after the
60 s cadence, `docs/excepcion-2026-12-08.md`), ordered by the owner by approving a plan ("Fidelidad + ruta nueva") that listed these
changes. The plan left the exposure cap (5 000 or 10 000 USD) as the owner's decision and recommended 10 000; it was approved
without a choice between them, so 10 000 is the recommendation taken as the default, and it is a single constant
(`EXPOSURE_CAP`) the owner can change before the code ships. `docs/criterio-test.md` is not edited and the entry rule is not touched.

## What was wrong (evidence: `docs/autopsia-sesiones.md`, 7 December rows)
- The 5 000 USD budget applied to each order alone: up to 17 085 USD held at once.
- The 50 USD loss cap was checked on the planned price: risk at the fill was 54.92 and 51.05 USD, a real loss reached 50.09 and
  NFLX on 7 December lost 50.96 USD (this one is from the journal; the autopsy covers 2 to 4 December). Measured entry slippage is 27 c a share.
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

## What the cap and the margin would have done to the 17 real trades (2 to 7 December)
The journal has no exit time, so the exact replay is not possible. Pessimistic bound (no position leaves before the close):
- 10 000 USD cap: up to 7 of 17 trades blocked (TSLA and ORCL on the 2nd, AMD and ORCL on the 3rd, AMD, NVDA and ORCL on the 7th).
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
- The code fingerprint in `row.run.code` goes from `2b386a9c14e6` (cadence fix, first session 8 December) to `2c649e091020`
  (first session: the first trading day after this ships). Reports keep the groups separable.
- The exposure cap and the slippage margin change which trades are sent and their size, so results before and after are not
  pooled for criterion 2. Rows from the new code can show `shares_sized` greater than `shares`.
- Criterion 3 (calibration of `p_target`) is untouched: the time machine still only informs.
