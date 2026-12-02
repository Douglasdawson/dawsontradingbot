#!/bin/sh
# One container, two processes: the runner (the forward test) and the read-only panel.
# If either dies the container exits so Coolify restarts it (an unhealthy container is not restarted).
set -e
: "${TRADER_HOME:=/data/trader}"
mkdir -p "$TRADER_HOME"
[ -f "$TRADER_HOME/config.json" ] || cp /app/forward/config.json "$TRADER_HOME/config.json"
cd "$(dirname "$TRADER_HOME")"      # the skills' relative trader/... paths land in the volume
python3 /app/forward/runner.py daemon --home "$TRADER_HOME" --config "$TRADER_HOME/config.json" &
RUNNER=$!
python3 /app/panel/panel.py --dir "$TRADER_HOME" --host 0.0.0.0 --port 80 --require-heartbeat &
PANEL=$!
trap 'kill $RUNNER $PANEL 2>/dev/null' TERM INT
# A runner that is alive but wedged (no heartbeat for 10 min, after a 200 s grace) is as dead as one that exited.
UP=0
while kill -0 "$RUNNER" 2>/dev/null && kill -0 "$PANEL" 2>/dev/null; do
  sleep 5; UP=$((UP + 5))
  if [ "$UP" -gt 200 ] && [ -z "$(find "$TRADER_HOME/heartbeat.json" -mmin -10 2>/dev/null)" ]; then
    echo "runner heartbeat is older than 10 min; restarting the container" >&2
    break
  fi
done
echo "a process exited or hung; stopping" >&2
kill "$RUNNER" "$PANEL" 2>/dev/null || true
exit 1
