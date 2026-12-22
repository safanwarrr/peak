#!/bin/bash
# Stage demo: plays last night's red card story (a recording) to the replay page and the phone. Works from any folder.
cd "$(dirname "$(readlink "$0" || echo "$0")")" || exit 1
if pgrep -f "^[^ ]*[Pp]ython[^ ]* -u worker.py --replay" > /dev/null; then
  echo "The demo is already playing. Wait for it to finish (about 2 minutes), then try again."; exit 1
fi
# no other demo is running, so free the last one's alert turn: otherwise the buzz comes late
.venv/bin/python -c "from db import get_db; get_db().locks.delete_one({'_id': 'telegram-send:peak_replay'})"
echo "Demo started. Open https://peak-blush.vercel.app/?replay=1 - your phone buzzes in about 50 seconds."
.venv/bin/python -u worker.py --replay data/clips/clip_20261221_2124_chelsea-var.jsonl --speed 12 > logs/replay.log 2>&1 &
W=$!; trap 'kill $W 2>/dev/null; echo; echo "Demo stopped."; exit' INT TERM
SENT=0
while kill -0 $W 2>/dev/null; do
  sleep 1
  N=$(grep -c "\[alerts\] sent" logs/replay.log)
  if [ "$N" -gt "$SENT" ]; then SENT=$N; echo "Buzz $N sent: $(grep '\[alerts\] sent' logs/replay.log | tail -1 | cut -d"'" -f2)"; fi
done
wait $W && echo "Demo finished." || { echo "Demo hit a problem:"; tail -3 logs/replay.log; }
