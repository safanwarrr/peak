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
1. All weekend: Peak running live, recording, to catch real stories for the demo.
2. Switch to learned settings only when they prove better. Keep the hand-set new-word rate and streak
   until there are ~50 feedback taps (at least 10 "Useful" and 10 "Not a story"), then use the learned
   values only if they would have done better on those taps. Same check for the junk filter: it already
   waits for 20 taps (5 of each), but must also beat the current filter on them before it takes over.
3. Peak accounts: a login / signup page on the website (email and password). Each journalist's account
   page has a QR code that opens the Telegram bot with a one-time code, linking their Telegram so Peak
   Alerts messages them. The same page has a slider for sensitivity and boxes for their topics and
   outlets; these settings move off Telegram (the bot just sends alerts and the feedback buttons).
   The /join page then sends people to sign up instead of straight to the bot.

Dropped after testing: the Hawkes-process forecast (in 23 recorded hours no real story was spotted
before its peak, so there was nothing to forecast). Later, needs days of recordings: a slow-burn
detector for stories like "Avengers: Doomsday" that stay steady all day instead of jumping.

## Demo (Mon)
- Open with a real, sourced figure about the journalist's problem.
- Room moment: judges scan the QR, their phones buzz when a story starts rising.
- 60-second captioned video in Fit's style (laptop + phone), rehearse the pitch.
