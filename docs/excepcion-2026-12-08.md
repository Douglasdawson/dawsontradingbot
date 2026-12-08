# Exception to the code freeze: 60 s cadence of the runner loop (2026-12-08)

`docs/decision-2026-12-02.md` freezes `forward/` for the 10 sessions. This note records one exception, ordered by the owner on
2026-12-08 ("arregla el bucle a 60 s exactos"). `docs/criterio-test.md` is not edited.

## What was wrong
The loop slept 60 s after each pass, and a pass takes about 5 s, so the real cycle was about 65 s. `coverage.json` counts one
minute per successful pass, so every session showed 365 of 395 minutes (92.4 %) on 2, 3, 4 and 7 December, under the 99 % of
criterion 1 and close to the 90 % immediate stop, with no downtime at all. One minute in thirteen had no pass.

## What changed
- `forward/runner.py`: `pause(t0)` sleeps until 60 s after the pass STARTED, never a negative time (a pass over 60 s does not
  sleep). The loop takes `t0 = time.monotonic()` at the top of each pass.
- `forward/test_runner.py`: one test for the two cases.
- Nothing else: no change to the entry, the sizing, the limits, the symbols or `config.json`.

## What it does to the test
- The code fingerprint in `row.run.code` goes from `6ce8b4a2499b` (since 5 December) to `2b386a9c14e6`. That hash ran for a few hours of 8 December before market open and no session: it shipped, and was replaced the same morning by `d5a177c08cd8` (`docs/excepcion-2026-12-08-fidelidad.md`), so the first session with the 60 s cadence is 8 December with `d5a177c08cd8`.
  Reports keep the groups separable.
- Coverage of sessions 2 to 7 December stays at 92.4 % as measured; it is a cadence effect, not an outage. From the first
  session with the new code it should read about 100 %.
- Entries wait for the next pass, so the wait between the bar closing and the order is about 5 s shorter on average. Entries
  and exits are not otherwise touched.
- The 60 s poll also drives the flat-by pass, which now starts closer to flat-by (it was up to 65 s late).
