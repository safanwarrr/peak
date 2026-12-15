# Peak demo: checklist and 60-second script

## Before you go on stage (in order)
1. Laptop plugged in, lid open, Wi-Fi working.
2. Live Peak running in the "Peak live (DON'T CLOSE)" tab: http://localhost:8501 shows posts per
   second going up and no "warming up" message. If it is stopped: `./run.sh` (needs 15 minutes).
3. Close every old replay (Ctrl+C in its tab), so port 8503 is free.
4. Practise both replays once, then leave them stopped:
   - Real: `./run.sh --replay data/clips/real_thearchers_20261214.jsonl --port 8503`
     (card "The Archers buzz" after about 40 s)
   - Simulated: `./run.sh --replay data/clips/SIMULATED_northern_lights.jsonl --port 8503`
     (card after about 40 s, "Called it" after about 2 min: said 17:21 at 17:06, real peak 17:21)
5. Browser tabs open in this order: 8501 (live), 8503 (replay).
6. Backup if the Wi-Fi fails: the replays need the database online too, so take screenshots of
   both replays now and keep them on the desktop.

## On stage
- Start the SIMULATED replay about 1 minute before you reach that part of the script, so the
  "Called it" panel is ready when you get there (it takes about 2 minutes).
- Say "this one is simulated" BEFORE showing the Northern Lights part.

## 60-second script (about 150 words)
> "Trends on social media are spotted after they've already peaked. Peak spots them as they rise.
>
> It reads every English post on Bluesky, about 30 a second, live, and counts every word in
> MongoDB Atlas. When a word is used far more than normal, it's flagged. [Show live page, 8501.]
>
> Here's a real one from last night: people posting about The Archers right after it aired. An AI
> read the posts and wrote the title and one-line explanation. [Show The Archers replay.]
>
> Peak also guesses when a trend will be at its busiest. Real Bluesky spikes were too sudden to
> test that, so this next one is simulated: made-up posts mixed into a real day. Fifteen minutes
> ahead, Peak said 17:21, and it peaked at 17:21. [Show Called it.]
>
> And it grades itself honestly: on 294 simulated trends it's about 14% closer than guessing
> 'it's peaking now', and the Scoreboard shows its false alarms too."

## Honest answers if judges ask
- "Is the forecast proven on real data?" No. In 23 hours of real posts every spike was already
  at its busiest when flagged. It's tested on simulated trends: 5.5 min average error vs 6.4 for
  the lazy guess (294 trends it was never tuned on).
- "How many false alarms?" In those 23 hours: 8 spikes flagged, 2 false alarms (25%); most of the
  rest were automated weather bots, and one was a real trend (The Archers).
- "Where is MongoDB used?" Word counts per minute in a time-series collection (a table built for
  data stamped with times) that deletes old rows by itself; posts with their meaning stored as
  numbers, searched with Atlas Vector Search to group posts about the same thing; the saved AI
  answers; and the Scoreboard.
- "What does it cost?" Nothing: Atlas free tier, Groq's free AI tier, Bluesky's free public feed.
