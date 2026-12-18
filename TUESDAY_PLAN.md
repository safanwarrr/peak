# Plan for the Deen Developers buildathon (Tuesday 22 Dec)

Goal: Peak is a tool for a breaking-news journalist, not a dashboard.
Slogan: "Know what's breaking before it peaks."
Rule: every feature must help the journalist do their job. No self-promotion features
(no "Called it", no scoreboards, no "beat the BBC" counters).

## Done
- Next.js website on Vercel (peak-blush.vercel.app): Breaking now + per-story briefing with sources.

## Build (in order)
1. Fri: Telegram alerts (push when a story starts rising, links to its briefing) + QR code so
   judges can join the bot on their own phones during the demo.
2. Sat: Follow your beat: pick topics, only get alerts for matching stories (MongoDB Vector Search).
3. Sat: First source: the earliest post that started the story, top of the briefing.
4. Sun (if time): Bot campaign warning: many accounts posting near-identical text (Vector Search).
5. All weekend: Peak running live to catch real stories for the demo.

## Demo (Mon)
- Open with a real, sourced figure about the journalist's problem.
- Room moment: judges scan the QR, their phones buzz when a story starts rising.
- 60-second captioned video in Fit's style (laptop + phone), rehearse the pitch.
