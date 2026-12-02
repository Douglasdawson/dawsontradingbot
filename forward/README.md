# forward/ - the forward test

`runner.py daemon` ticks every 60 s: entry -> exit -> time machine -> size -> risk for each symbol, one journal row per
(date, symbol) in `$TRADER_HOME/journal.jsonl`. `broker.py` mirrors PASSed orders to Alpaca paper.

## Paper mirror (opt-in: `FORWARD_EXECUTE=alpaca-paper`, `ALPACA_API_KEY`, `ALPACA_SECRET_KEY`)
- Fixed paper URL, account must be `PA...`; any other account disables the broker (fatal, nothing is touched).
- The row is written with `broker.cid` before the order is sent (`client_order_id = fwd-<date>-<SYM>`), so a lost
  answer is adopted by id on the next pass instead of orphaning a position.
- A trigger found more than `STALE_MIN` minutes after its bar closed (restart, Yahoo gap) is journaled but never sent.
- Flat-by (`min(flat_by, close - 5 min)`) flattens by symbol; from 2 min before the bell a sweep closes whatever is
  left in the account and reports it in `watch.broker.leftover`.
- Reconcile reads the real fills after the close and retries every pass until the exit is known.
- Every row carries `run: {code, cfg, symbols}` (hash of the code and config that produced it).

## Alerts
`watch.json.alerts` lists what needs a human. With `HC_PING_URL` set the runner pings healthchecks.io every pass
(`/fail` when a pass failed or there are alerts); no ping in the check's period = the daemon is dead.
The entrypoint restarts the container if the heartbeat is older than 10 min.

## Data shadow (Alpaca data next to Yahoo; comparison only, never decides)
Active when `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` are set (turn off with `DATA_SHADOW=off`). Yahoo still decides every
trade. `marketdata.py` (read-only, `data.alpaca.markets`, free plan):
- While the market is open, one request per symbol per pass to Alpaca (IEX) and a pass-through around `E.yahoo_get` note how
  many seconds after a bar closed each source first showed it. Memory only; the first failure ends that pass's requests.
- 20 min after the bell it downloads the day (IEX = one exchange in real time, SIP = all exchanges, 15+ min old) plus 60 days,
  compares with Yahoo in cents, and runs trader-entry's own rule on each source to see if the same trigger would have fired.
  Result: `$TRADER_HOME/shadow/<date>.json`, summarised in plain Spanish in the next morning's Telegram detail.
- Not covered yet: the Time Machine's `p_target` is not recomputed on Alpaca bars (only the count of usable 78-bar days).
- Changing the source that decides is a rule change: new version of `docs/criterio-test.md` and the session count restarts.
