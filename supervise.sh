#!/bin/bash
# Keeps a command running: if it stops (a crash), it is started again. The wait grows 10 s, 20 s, 40 s ... up to
# 5 min while it keeps crashing quickly, and goes back to 10 s once it has run for 10 minutes.
#   ./supervise.sh LOGFILE command args...
LOG="$1"; shift
CHILD=""
trap '[ -n "$CHILD" ] && kill $CHILD 2>/dev/null; wait $CHILD 2>/dev/null; exit 0' INT TERM
WAIT=10
while true; do
  START=$(date +%s)
  "$@" >> "$LOG" 2>&1 &
  CHILD=$!
  wait $CHILD
  CODE=$?
  RAN=$(( $(date +%s) - START ))
  [ $RAN -ge 600 ] && WAIT=10
  MSG="[supervise] $(date '+%H:%M:%S') worker stopped (exit $CODE) after ${RAN}s; restarting in ${WAIT}s"
  echo "$MSG" | tee -a "$LOG"
  sleep $WAIT &
  CHILD=$!
  wait $CHILD
  WAIT=$(( WAIT * 2 > 300 ? 300 : WAIT * 2 ))
done
