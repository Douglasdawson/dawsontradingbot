# Pending (not done on purpose; none blocks the paper test)

- `trader-alerts`: `before_close` subtracts twice on early-close days.
- NYSE calendar only covers up to 2027-2028 and lives in 5 copies.
- Scanner does not write `level`; dead Stooq fallback; `parse_yes("si")` with accent.
- `trader-risk`: `--state`, `--portfolio`, `--prices` are not fed per symbol (the day limits are enforced in the runner via `daily_block`).
- No PDT or equity check before sending (paper account has 100 000 USD).
- Coolify: `ALPACA_*` and `PANEL_*` are build-time flags; should be runtime only.
- Dockerfile runs as root and the base image is not pinned by digest.
- README is the upstream one and does not describe the fork; no CI.
- Commits in this public repo carry the owner's email.
- `config.json` is copied to the volume only if missing: later edits in the repo do not reach production.
- Journal does not store MAE/MFE or the bars; no retention policy for `days/`.
- Panel findings from the 2026-12-02 audit (open-symbol in "Hoy", stale watch age, unescaped sinks, security headers) are with the panel session.
- Data shadow: after >= 3 sessions of `shadow/<date>.json`, write `docs/datos-yahoo-vs-alpaca.md` with the verdict (can Alpaca replace Yahoo as the trigger source? is paid real-time SIP needed?). The morning comparison is only sent for days with trades.
- Data shadow: recompute the Time Machine on Alpaca bars (`--offline`) to see how much `p_target` moves.
- Decision after the backtests (ORB closed, test continues as pipeline validation, no 60-session extension for this rule): `docs/decision-2026-12-02.md`.
