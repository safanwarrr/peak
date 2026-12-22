# Peak: know what's breaking before it peaks

Peak reads every English post on Bluesky as it is written (about 30 a second), spots the words
that suddenly take off, explains each story in one line with AI, and sends it to a journalist's
phone. It was made for newsrooms.

**[Watch the demo](video/demo/peak-demo.mp4)** (a screen recording; real posts from 21 Dec 2026, replayed) ·
[short trailer](video/peak-linkedin/peak-linkedin.mp4) · [website](https://peak-blush.vercel.app)
(it says "Offline" when Peak's reader isn't running)

Built in London in December 2026, first for the MongoDB × HYPE Buildathon and then reshaped for
journalists for the Deen Developers buildathon.

## What a journalist gets
- **An alert on Telegram** when a story starts rising, with a link to its briefing.
- **A briefing page**: what it's about, whether it's still growing, and the most-shared posts.
- **Who's covered it yet**: whether any of 18 big news outlets on Bluesky has posted it.
- **Only their beat**: they pick topics, how many alerts they get, and extra outlets to watch.

## How it works
1. **Read**: `jetstream.py` connects to Bluesky's free public feed (Jetstream).
2. **Count**: `counter.py` counts every word and two-word phrase per minute in a MongoDB Atlas
   time-series collection.
3. **Spot**: `detector.py` learns each word's normal level and flags a surprising jump
   (negative-binomial surprise with Benjamini–Hochberg). `slow.py` looks for slow-building stories
   (CUSUM and Bayesian changepoint).
4. **Filter**: `junk.py` hides bots and spam (logistic regression, a "posts on a schedule" check
   and a Beta-Binomial reputation for each account).
5. **Group and explain**: `trends.py` merges words about the same story using Voyage AI embeddings
   and Atlas Vector Search; `explainer.py` asks a Groq model for a title and one line.
6. **Check the news**: `newsrooms.py` watches the outlets' official Bluesky accounts.
7. **Tell people**: `alerts.py` runs the Telegram bot; `web/` is the Next.js website on Vercel.

## Honest results
- **Junk filter**, leave-one-out test on 163 hand-labelled flags: 46 of 46 real stories kept and
  90 of 117 junk flags hidden (101 with journalists' votes).
- **Labels** were made by one person on a small sample, mostly sport and US news.
- **Misses**: stories spread over many different words, or that build slowly, are often missed.
- **Peak time**: guessing when a story will peak was not proven on real data, so the website says
  whether a story is growing or slowing instead.
- Not tested with many users at once. Full details, including failures, are in
  [TEST_RESULTS.md](TEST_RESULTS.md).
- `SIMULATED_*` and `TEST_*` clips contain made-up posts mixed into real ones, for testing only.

## Run it
```bash
python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env      # then fill in your own MongoDB, Voyage and Groq keys (Telegram is optional)
./run.sh                  # live, with a 15-minute warm-up; local dashboard at http://localhost:8501
./run.sh --replay FILE    # replay saved posts
cd web && npm install && npm run dev   # the website
```
Recordings are not in the repo. Everything runs on free tiers.
