# Pre-registered criterion for the forward test (APPROVED by the owner on 2026-12-02, before the first session with the mirror ON)

Written on 2026-12-02, before the first session with the Alpaca paper mirror ON. Not to be edited after the fact.

## What the test can and cannot show
About 25 to 30 effective trades fit in 10 sessions with the original 5 symbols (the watchlist became 10 on 2026-12-02, before the first mirrored session: TSLA NVDA META GOOGL ORCL JPM XOM COST AMD NFLX; the trade cap of 5 per day still applies). That cannot prove profitability. It validates the
pipeline, measures simulated vs real execution and calibrates the Time Machine. Real money is not an outcome.

## Success (10 sessions counted from 2026-12-02)
1. Clean pipeline: 0 positions held overnight, every PASSed order accepted by the broker, tick coverage >= 99 % between 09:30 and 16:05 ET.
2. Execution: mean |R simulated - R real| per trade < 0.15 R.
3. Calibration: mean `p_target` predicted within +/- 15 percentage points of the observed target rate.

## Immediate stop
One position held overnight, or coverage < 90 % in any session, or real cumulative paper loss of 250 USD.

## If it passes
Extend to at least 60 sessions with the rules frozen (same symbols, config and code hash in `row.run`) before any talk of real money.
