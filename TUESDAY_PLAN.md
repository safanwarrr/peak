# Plan for the Deen Developers buildathon (Tuesday 22 Dec)

Goal: Peak is a tool for a breaking-news journalist, not a dashboard.
Slogan: "Know what's breaking before it peaks."
Rule: every feature must help the journalist do their job. No self-promotion features
(no "Called it", no scoreboards, no "beat the BBC" counters).

## Done
- Next.js website on Vercel (peak-blush.vercel.app): Breaking now + per-story briefing with sources.
- Telegram alerts (@peak_breaking_bot): a push with an "Open briefing" button when a story starts rising.
- Who's covered it yet: watches 18 verified news outlets on Bluesky (BBC News has no official account).
- Momentum label (still growing / holding steady / slowing down / over) instead of the peak-time forecast.

## Build together (after the discussion)
1. Surprise-score spotting: each word judged against its own usual ups and downs, false alarms capped
   at 1 in 10 (Benjamini-Hochberg). Tested on 23 recorded hours: caught #thearchers a minute earlier and
   real live-sport stories the fixed bar missed (experiments/surprise_test.py).
   No settings fixed by us: learning speed, minimum accounts and minutes-in-a-row are learned from the
   recorded data; the one human choice (how many false alarms are acceptable) goes to the journalist:
   a sensitivity setting in the Telegram bot ("more alerts, some false" / "only the sure ones").
   Same maths for the growing/slowing label: "still growing" only when the change is bigger than this
   story's usual wobble, instead of the fixed ±15% over 5 minutes.
   Journalists can add their own outlets to "Who's covered it yet" (e.g. their local paper or a rival),
   on top of the 18 watched by default.
2. Bot and spam filter, no AI needed: a story is junk if half its posts are near-copies, 3 accounts write
   most of it, or it bursts at the same minute past the hour as earlier hours. Tested on the surprise
   rule's 59 flags: removed 41, all genuine junk (weather bots, a copy-pasted shop advert, scheduled
   forecasts); kept 18, about 14 real stories (experiments/junk_test.py). Runs before the AI, so the
   AI's 100-a-day allowance goes on real stories. Doubles as the "possible coordinated campaign" warning.
   Cut-offs not fixed: a mixture model finds the natural junk/real split in the three scores and keeps
   re-learning it; a "Not a story" button on alerts and briefings collects journalists' verdicts, and once
   there are enough, logistic regression learns how much each signal should count. Starts from the
   tested cut-offs until then.
3. First source: the earliest post that started the story, top of the briefing.
4. Follow your beat: pick topics, only get alerts for matching stories (MongoDB Vector Search).
   No fixed match cut-off: Rocchio relevance feedback. Each "Not my beat" tap, or opened briefing,
   moves that journalist's topic towards stories they want and away from ones they don't.
5. QR code so judges can join the bot on their phones during the demo.
6. All weekend: Peak running live, recording, to catch real stories for the demo.

Dropped after testing: the Hawkes-process forecast (in 23 recorded hours no real story was spotted
before its peak, so there was nothing to forecast). Later, needs days of recordings: a slow-burn
detector for stories like "Avengers: Doomsday" that stay steady all day instead of jumping.

## Demo (Mon)
- Open with a real, sourced figure about the journalist's problem.
- Room moment: judges scan the QR, their phones buzz when a story starts rising.
- 60-second captioned video in Fit's style (laptop + phone), rehearse the pitch.
