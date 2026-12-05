# Exception to the code freeze: flat-by close fixed mid-test (2026-12-05)

`docs/decision-2026-12-02.md` says the 10 sessions run with "same symbols, config and code hash" and that nothing in `forward/`
is touched. This note records one exception, ordered by the owner. `docs/criterio-test.md` is not edited.

## What was wrong
In the first 3 sessions (2, 3 and 4 December) every position still open at flat-by (5 of 5) was sold 76 to 107 s late.
`broker.flatten` cancelled the bracket legs and tried to close 1 s later; the cancelled limit leg kept holding the shares for
11 to 21 s, Alpaca answered `403 insufficient qty available`, and the runner only tried again on its next pass, a minute
later. During that minute the position had no stop. Evidence per trade: `docs/autopsia-sesiones.md`.

## The order
Asked on 2026-12-05 whether to fix the flat-by close this weekend or wait until the 10 sessions were over, the owner answered
"vamos allá". The order covers this fix and nothing else.

## What changed
- `forward/broker.py`, `flatten`: the close is retried inside the same call while the answer is 403 (15 attempts, 1 s and then
  one every 2 s, about 30 s in all). A 404 still means "already out"; any other error still raises at once; when the attempts
  run out it raises as before and the runner's next pass is the backstop.
- `forward/test_broker.py`: one test for the three cases.
- Nothing else: no change to the entry, the sizing, the limits, the symbols or `config.json`.

## What it does to the test
- The code fingerprint in `row.run.code` changes from `af2087f04f79` (sessions 1 to 3) to `6ce8b4a2499b` (sessions 4 to 10). Reports
  keep the two groups separable.
- Criterion 2 (simulated vs real result) is affected only through flat-by exits, which should land closer to the simulator.
  Entries are untouched, and they are most of the gap (27.01 of 35.29 USD in sessions 1 to 3).
- Worst case: 5 open positions each taking the full 30 s. The fifth is tried about 2 min after the first, before the bell;
  the end-of-day sweep (2 min before the bell, same pass) still closes whatever is left.

## Not fixed, on purpose
The runner polls every 60 s, so the pass that starts the close runs up to a minute after flat-by (6 to 31 s in sessions 1 to 3).
That wait stays; the position keeps its stop during it.

## How it is confirmed
It cannot be proven with the market closed (there is no position to close). Confirmed when, in a session with a position open
at flat-by, the sale goes out in the same pass as the cancel (`tools/autopsy.py` check "flat-by close sold in the same pass")
and no 403 is logged. Until then: unit-tested and deployed, not verified live.
