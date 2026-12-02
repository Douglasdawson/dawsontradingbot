# dawsontradingbot (fork of Jakeschincariol/day-trader-skill)

Forward test of the opening-range breakout on the symbols in `forward/symbols.txt`, running 24/7 in a container
(runner + read-only panel). Orders that pass the risk check are mirrored to an **Alpaca paper** account.

## Untouchable without an explicit order from the owner (Ivan)
- `forward/` (runner, broker, config), `trader-risk/`, `trader-budget/`, `forward/symbols.txt`, `Dockerfile`.
- Paper only: the base URL in `forward/broker.py` is fixed and the account number must start with `PA`. Never add a path to live trading.
- `flat_by`, `max_loss_per_trade_usd`, `max_daily_loss_usd`, `max_trades_per_day` in `forward/config.json`.
- The paper account belongs to this bot alone: the end-of-day sweep closes EVERYTHING in it.
- Do not change the strategy mid-test: the pre-registered criterion is in `docs/criterio-test.md`.

## Deploy
- Push to main = deploy = container restart. Do not merge or push between 14:00 and 21:05 UTC on trading days
  (the runner restarts and may find a trigger late; late triggers are journaled but never sent).
- Tests: `python3 -m unittest discover -s tests` and `python3 -m unittest discover -s forward -p "test_*.py"`.

## Conventions
- No secrets, emails or paths in the repo (it is public). Keys live in the host environment only.
- No U+2014 in text files (`tests/test_repo.py` forbids it). The upstream skills stay unmodified so `git merge upstream/main` is clean.
- What is not done yet and why: `docs/pendiente.md`.
