# Peak: live trend radar for Bluesky

Built for the MongoDB × HYPE Buildathon, London, December 2026.

Peak reads every English post on Bluesky as it is written (about 30 a second), notices words
that are suddenly used far more than normal, asks an AI to explain each one in a line, guesses
when it will be at its busiest, and grades those guesses against the lazy guess "it's peaking now".

## How it works
1. **Read**: `jetstream.py` connects to Bluesky's free public feed (Jetstream).
2. **Count**: `counter.py` counts every word and two-word phrase per minute and stores the counts
   in a MongoDB Atlas time-series collection that deletes rows older than 6 hours by itself.
3. **Spot**: `detector.py` keeps a normal level for every word and flags a word that is far above
   it for two minutes in a row.
4. **Group and explain**: `trends.py` stores the posts with their meaning as numbers (Voyage AI
   embeddings) and uses Atlas Vector Search to merge words about the same story; `explainer.py`
   asks a free Groq model for a title, a one-line explanation and a "safe to show" check.
5. **Forecast**: `forecast.py` fits a rise-and-fall curve to each trend and gives a time with a range.
6. **Grade**: `backtest.py` replays saved posts through the same code and fills the Scoreboard
   and "Called it" panels; `dashboard.py` is the Streamlit web page.

## Honest results
- Real data (23 hours of Bluesky, 14–15 Dec): 8 spikes flagged, 2 false alarms; one real trend
  (#thearchers after the radio show aired), the rest automated weather bots. Every real spike was
  already at its busiest when flagged, so the forecaster is **not yet proven on real data**.
- Simulated trends (294, never used for tuning): Peak's peak-time guess is off by 5.5 minutes on
  average vs 6.4 for "it's peaking now", about 14% better (`experiments/bench.py`).
- `SIMULATED_*` and `TEST_*` clips contain made-up posts mixed into real ones and are for
  demonstration only.

## Run it
```bash
python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env      # then fill in your own MongoDB, Voyage and Groq keys
./run.sh                  # live; page at http://localhost:8501 (15-minute warm-up)
./run.sh --replay FILE    # replay saved posts at 30x
python backfill.py 2026-12-15T05:10 2026-12-15T15:26   # download past posts (Bluesky keeps about a day)
```
Everything runs on free tiers.
