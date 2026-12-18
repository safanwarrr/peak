#!/usr/bin/env bash
# Start Peak: the worker in the background and the dashboard in front.
#   ./run.sh                                  live from the Bluesky firehose
#   ./run.sh --replay data/clips/clip_X.jsonl replay a saved file (skips to the spike, 30x through its rise and fade, then 180x)
#   ./run.sh --replay FILE --speed 20         ...or any speed
#   ./run.sh --record-only                    live, but no AI requests (save posts, spot spikes; e.g. overnight)
# Stop with Ctrl+C (stops both).
set -euo pipefail
cd "$(dirname "$0")"

REPLAY=""; SPEED=30; PORT="${PORT:-8501}"
while [ $# -gt 0 ]; do
  case "$1" in
    --replay) REPLAY="$2"; shift 2 ;;
    --speed)  SPEED="$2"; shift 2 ;;
    --port)   PORT="$2"; shift 2 ;;
    --record-only) export PEAK_RECORD_ONLY=1; shift ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

if [ ! -f .env ]; then
  echo "Missing .env: copy .env.example to .env and fill in your keys."; exit 1
fi
if [ ! -x .venv/bin/python ]; then
  echo "Setting up Python environment (first run only)..."
  if command -v uv >/dev/null; then uv venv --python 3.11 .venv && uv pip install --python .venv/bin/python -r requirements.txt
  else python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt; fi
fi
if [ -n "$REPLAY" ] && [ ! -f "$REPLAY" ]; then
  echo "Replay file not found: $REPLAY"; ls data/clips/*.jsonl 2>/dev/null | sed 's/^/  available: /'; exit 1
fi

if lsof -ti tcp:"$PORT" >/dev/null 2>&1; then
  echo "Port $PORT is already in use: is Peak already running in another tab? Stop it with Ctrl+C there, or use --port 8502."
  exit 1
fi
.venv/bin/python preflight.py ${REPLAY:+--replay} || exit 1

mkdir -p logs
if [ -n "$REPLAY" ]; then
  echo "Replaying $REPLAY at ${SPEED}x into the replay database"
  .venv/bin/python -u worker.py --replay "$REPLAY" --speed "$SPEED" > logs/replay.log 2>&1 &
  export PEAK_DASH_DB="$(.venv/bin/python -c 'import config; print(config.MONGODB_DB + "_replay")')"
  export PEAK_REFRESH_S=3   # replays move fast, so refresh the page more often
else
  echo "Going live on the Bluesky firehose${PEAK_RECORD_ONLY:+ (record-only: no AI requests)}"
  : > logs/worker.log
  # live: if the worker crashes, it is started again by itself (supervise.sh)
  ./supervise.sh logs/worker.log .venv/bin/python -u worker.py &
  unset PEAK_DASH_DB
fi
WORKER=$!
DASH=""
BT=""
cleanup() {
  trap - INT TERM EXIT
  echo; echo "Stopping Peak..."
  [ -n "$BT" ] && pkill -P $BT 2>/dev/null
  kill $WORKER $DASH $BT 2>/dev/null || true
  wait 2>/dev/null || true
  exit 0
}
trap cleanup INT TERM EXIT

LOG=$([ -n "$REPLAY" ] && echo logs/replay.log || echo logs/worker.log)
echo "Worker running (log: $LOG). Dashboard: http://localhost:$PORT"
.venv/bin/streamlit run dashboard.py --server.port "$PORT" --server.headless true &
DASH=$!
if [ -n "$REPLAY" ]; then
  # replay: grade the replayed file in the background (the page keeps it hidden until the replay gets there)
  ( sleep 5; .venv/bin/python backtest.py --db "$PEAK_DASH_DB" "$REPLAY" > logs/replay_backtest.log 2>&1 ) &
  BT=$!
else
  # live: regrade Peak on every saved hour of real posts now and every 30 minutes (the Scoreboard)
  ( while true; do .venv/bin/python backtest.py >> logs/backtest.log 2>&1; sleep 1800; done ) &
  BT=$!
fi
# if either one stops, stop the other too
while kill -0 $WORKER 2>/dev/null && kill -0 $DASH 2>/dev/null; do sleep 2; done
if [ -n "$REPLAY" ] && kill -0 $DASH 2>/dev/null; then
  # replay finished: keep the page up so the graded result stays on screen
  echo "Replay finished. The dashboard stays up; press Ctrl+C to stop."
  wait $DASH 2>/dev/null || true
elif ! kill -0 $WORKER 2>/dev/null; then
  echo "Worker stopped unexpectedly; see $LOG"
fi
