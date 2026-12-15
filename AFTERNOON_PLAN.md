# Afternoon plan (hackathon starts 19:00, 15 Dec)

Overnight: `./run.sh --record-only` in the "Peak recording (keep open)" tab saves real posts and
spots spikes with zero AI requests; `caffeinate` keeps the Mac awake while it runs.
Groq's free tier: 100 requests a day per model, refilling about 4 an hour, so all three models
should be about full by the afternoon.

## 1. Check the night's catch (~20 min)
- `tail logs/backtest.log` and the page's Scoreboard / Called it: how many real trends were
  flagged, graded, called?
- Pick the best real trend and cut a replay clip around it (for the demo, instead of the fake
  TEST file). If none is good, say so honestly and demo live plus the TEST file clearly labelled.

## 2. Before going live with AI again (~30 min)
- Fix: if every AI model is used up, a new trend is hidden (no safety check). Show a plain card
  ("spike in 'word', explanation unavailable") or keep it hidden with a visible note instead.
- Restart with `./run.sh` (AI on).

## 3. Milestone 7: demo checklist and 60-second script (~1 h)
- Use the honest numbers: on 294 fresh simulated trends Peak misses the peak by 5.5 min on
  average vs 6.4 for the naive guess (about 14% better); noise floor about 2 min.
- Called it rule: at least 5 min ahead, off by at most 10% of the warning time.

## 4. Architecture slide (~20 min)
Time-series collection, TTL, Atlas Vector Search, LLM cache, backtest scoreboard.

## 5. Ask Peak (only if time is left)

## Known honest caveats
- Replays store counts of 5 or more (live: 3 or more); default replay speed 30x.
- The backtest groups words by shared posts, live groups them with AI embeddings.
- Both TEST clips contain fake injected posts: never present them as real.

## Status at 16:15 (before leaving for the venue)
- Done: AI-ran-out fix, AI back on, backfill.py (downloaded 23 h of real posts).
- Real demo clip: data/clips/real_thearchers_20261214.jsonl (real #thearchers, 19:06 on 14 Dec).
- Simulated Called-it clip: data/clips/SIMULATED_northern_lights.jsonl (page shows a SIMULATED banner;
  at 17:06 Peak says 17:21, real peak 17:21). Always say out loud it is simulated.
- Honest finding: in 23 h of real posts every spike peaked the minute it was flagged, so no real forecast was gradable.
- Next at the venue: restart ./run.sh (15 min warm-up), then Milestone 7 (checklist + 60 s script).
