# What I built overnight (Fri 18 Dec)

Everything is committed and pushed; Vercel has deployed it.

## Built and tested
- **Smarter spotting:** each word learns its own normal level and wobble, and Peak flags it when it's surprising, while keeping false alarms in check. Tested on 23 recorded hours: it still catches The Archers (19:04), Kudus (20:21) and Larkin (01:11).
- **Slow rises:** a word learns its wobble slowly from minutes that already look surprising. Without this, the slow-rising Northern Lights clip was never flagged; with it, it's flagged at 17:05.
- **Junk filter, no AI:** it judges copy-paste, repeat accounts and on-the-hour schedules. It ran before the AI in the real Archers replay: bot weather posts ("iembot") were thrown out, The Archers was kept.
- **Possible campaign warning** on the website and in alerts.
- **"First post Peak saw"** on each briefing. In the Archers test this was a post at 18:50, 14 min before Peak's alert.
- **Growing / Steady / Slowing / Over label,** judged against each story's own wobble.
- **Telegram bot:**
  - /sensitivity, /beat (topics, matched by meaning), /outlet (your own outlets)
  - Useful / Not a story / Not my beat buttons, which teach the junk filter and your beats
  - tested with a fake chat, then cleaned up
- **Website:**
  - Useful / Not a story buttons on each briefing
  - /join page with a big QR code for the demo
  - "Get alerts" button on the home page

## Honest caveats
- The new-word rate and the 2-minute streak are still hand-checked, not learned; they need journalists' feedback to tune.
- The "repeat accounts" signal is weak: real live chats like The Archers score 0.31 on it.
- The default sensitivity is now "only the sure ones". At looser levels, about half of what got through the junk filter on recorded data was noise, such as words like "upload".
- **The SIMULATED Northern Lights clip is now thrown out as junk,** because its fake posts are near-copies (copy 0.95). The filter is right to do that, so **demo with the real Archers clip.**
- I could NOT restart your live Peak: the app blocked me from closing your "Peak live (keep open)" tab because you typed in it. Press Ctrl+C there, then run `./run.sh`.
