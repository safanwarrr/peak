# Peak: full test plan

**Goal:** check how Peak behaves in every situation it can meet: normal use, edge cases, mistakes by users, outages and attacks.
Nothing here has been run yet. This is the plan to review first.

**Who runs each test**
- 🤖 **Me:** automated (scripts, replays, the browser on your laptop, test accounts I create and delete).
- 👤 **You:** needs your phone, your Telegram or your eyes (about 25 tests, roughly 30 minutes).
- 🤝 **Both:** I set it up, you do one tap or check.

**Priority:** **P1** must pass before Tuesday, **P2** should pass, **P3** nice to know.

**Rules while testing**
- Test accounts use `@example.test` emails. Fake Telegram chats use negative ids. Everything is deleted afterwards.
- Replays go to the replay database only, so live data is never touched.
- Your real Telegram gets **no** test messages unless a test is marked 👤 or 🤝.
- Every result is recorded honestly: pass, fail (with the error), or couldn't test (and why).
- Bugs found are listed, not fixed silently. We decide together what to fix.

---

## A. Starting and stopping Peak

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| A1 | Normal live start | `./run.sh` | Preflight all OK; log shows "watching 18 news outlets", "alerts on", "warming up for 15 min" | 🤖 | P1 |
| A2 | `.env` missing | Rename `.env` for a moment | Clear message "Missing .env…", nothing starts | 🤖 | P2 |
| A3 | A key is wrong (MongoDB, Groq, Voyage, Telegram), one at a time | Run preflight with a bad value in a copy of the settings | Preflight names the broken service in plain words; Telegram off only switches alerts off | 🤖 | P2 |
| A4 | Port already in use | Start a second Peak on the same port | "Port … already in use" message, no second worker | 🤖 | P2 |
| A5 | Replay file doesn't exist | `./run.sh --replay nothing.jsonl` | "Replay file not found" plus the list of clips | 🤖 | P3 |
| A6 | Ctrl+C | Stop a running Peak | Worker, dashboard and background grader all stop; no leftover processes | 🤖 | P1 |
| A7 | Record-only mode | `./run.sh --record-only` | Posts saved, spikes spotted, **zero** AI calls, no alerts sent | 🤖 | P2 |
| A8 | Unknown option | `./run.sh --banana` | "Unknown option", exits | 🤖 | P3 |
| A9 | Two Peaks reading the bot at once | Start live while another live is running on another port | Only one reads Telegram, or a clear warning; no doubled alerts | 🤖 | P1 |

## B. Reading Bluesky (the firehose)

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| B1 | Normal stream | Watch 5 minutes of log | About 15–35 posts a second, lag under 2 s | 🤖 | P1 |
| B2 | Non-English post | Feed `parse()` a post tagged "fr" | Dropped | 🤖 | P1 |
| B3 | Post with no language tag | Feed one untagged post | Dropped, unless the account is a news outlet | 🤖 | P1 |
| B4 | Outlet post with no language tag | Feed a Reuters post without "en" | Kept for "who's covered it", **not** counted for trends | 🤖 | P1 |
| B5 | Deletes, likes, edits, empty text | Feed each type | All ignored | 🤖 | P2 |
| B6 | Broken JSON from Bluesky | Feed garbage | Skipped, Peak keeps running | 🤖 | P1 |
| B7 | Connection drops | Cut the network for 30 s (Wi-Fi off) | "failed", then reconnects on its own with growing waits; no crash | 🤝 | P1 |
| B8 | One Bluesky server down | Point the first address at a dead host | Moves to the next server | 🤖 | P2 |
| B9 | Laptop sleeps, then wakes | Close the lid for 5 min (sleep allowed) | Reconnects; the gap doesn't create fake spikes (the word counts jump) | 👤 | P1 |
| B10 | Huge post, emoji, links, other alphabets | Feed odd texts | Counted safely, no crash | 🤖 | P2 |
| B11 | Shared article headline | Post with an article card | Headline saved as the post's link | 🤖 | P3 |

## C. Spotting stories (the surprise maths)

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| C1 | Warm-up | Fresh start | No flags in the first 15 minutes; the website says "Warming up" | 🤖 | P1 |
| C2 | Real sudden story | Replay The Archers clip | #thearchers flagged at about 19:04–19:05 at the 1% level | 🤖 | P1 |
| C3 | Slow-building story | Replay the slow Northern Lights clip (spotting only) | "northern" flagged at about 17:05 | 🤖 | P1 |
| C4 | Normal busy words | 23 recorded hours | Everyday words ("love", "trump", "game") are **not** flagged | 🤖 | P1 |
| C5 | Overall false-alarm level | 23 recorded hours | About 59 flags at the 10% level, about 143 at 1% before the junk filter (matches the overnight numbers) | 🤖 | P1 |
| C6 | Brand-new word | A word never seen before, 2 posts | Not flagged (needs to be surprising for 2 minutes in a row) | 🤖 | P2 |
| C7 | One-minute blip | A word spikes for 1 minute only | Not flagged | 🤖 | P2 |
| C8 | Recording gap | Minutes after a gap | Not treated as a spike | 🤖 | P2 |
| C9 | The same word again later | A flagged word rises again an hour later | Not flagged twice in one run (known behaviour, recorded) | 🤖 | P3 |
| C10 | Learned settings file missing or broken | Hide `learned_settings.json` | Falls back to the defaults, logs it | 🤖 | P2 |
| C11 | Each flag gets a level | Inspect flags | Every flag has level 1%, 10% or 25% | 🤖 | P1 |
| C12 | Nobody wants that level | A 25% flag while everyone is on "sure ones" | Skipped before any AI is used ("nobody has chosen") | 🤖 | P1 |
| C13 | Speed | Time one minute's maths | Under 1 s with about 130,000 words tracked | 🤖 | P2 |

## D. Junk filter (bots, copy-paste, schedules)

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| D1 | Copy-paste bot | Replay (iembot weather bot) | Marked JUNK ("copy-paste posts"), not explained, no alert | 🤖 | P1 |
| D2 | Real event | The Archers | Kept (copy about 0.04) | 🤖 | P1 |
| D3 | On-the-hour schedule | A word posted at :00 for 3+ hours | Junk ("schedule") | 🤖 | P1 |
| D4 | Same few accounts posting | Fake burst from 2 accounts | Junk or campaign warning | 🤖 | P2 |
| D5 | Campaign but not junk | Mostly similar posts from many accounts | Kept, with the "possible coordinated campaign" warning in the briefing and the alert | 🤖 | P1 |
| D6 | Too few posts to judge | 3 posts | Safe default, no crash | 🤖 | P2 |
| D7 | Learns from taps | Add 20 fake "Not a story"/"Useful" labels (5+ each) | Switches from the mixture model to logistic regression and says so | 🤖 | P2 |
| D8 | Fewer than 20 taps | 3 labels | Stays on the mixture model | 🤖 | P2 |
| D9 | Re-learns every 30 min | Check the timer | Re-fits without blocking spotting | 🤖 | P3 |
| D10 | Offline junk test still holds | `experiments/junk_test.py` | Same numbers as before (41 removed, all genuine junk) | 🤖 | P2 |

## E. AI explanations (Groq)

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| E1 | Normal | Archers replay | Title, one line, category; title is 2–6 words | 🤖 | P1 |
| E2 | Adult or hateful story | Posts with adult labels | Hidden ("NSFW labels"), never on the site, never alerted | 🤖 | P1 |
| E3 | AI says "not safe" | Force `safe_for_demo: false` | Hidden | 🤖 | P1 |
| E4 | AI busy (429, per minute) | Simulate a 429 | Waits and retries, then explains | 🤖 | P1 |
| E5 | Daily AI limit used up | Simulate "per day" 429 | Moves to the next model; if all are used up, the story waits and is retried later; nothing crashes | 🤖 | P1 |
| E6 | AI returns rubbish | Return non-JSON or a missing key | Rejected, retried; no half-filled story on the site | 🤖 | P1 |
| E7 | AI invents facts | Read 10 explanations vs their posts | Nothing in the one-liner that isn't in the posts (checked by eye) | 🤝 | P2 |
| E8 | Usage per day | Count AI calls in 24 h of live | Well under 100/day/model (junk filter runs first) | 🤖 | P1 |
| E9 | Unexplained story | Kill the AI mid-call | `retry_unexplained` explains it later | 🤖 | P2 |

## F. Grouping words into one story

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| F1 | Same story, several words | "northern", "northern lights", "lights" | One story, not three | 🤖 | P1 |
| F2 | Different stories at the same time | Two unrelated flags in one minute | Two stories | 🤖 | P1 |
| F3 | Merge keeps the earliest first post and the strictest level | Inspect after a merge | `first_post` is the earliest; level is the minimum | 🤖 | P2 |
| F4 | Vector search not ready yet | New database | Waits, then falls back safely | 🤖 | P3 |

## G. Briefing details

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| G1 | First post Peak saw | Archers | The 18:50 post, "14 min before Peak spotted it", with the honest "may not be the very first" note | 🤖 | P1 |
| G2 | Momentum labels | Replay through the rise and fall | Growing → Steady → Slowing → Over, never jumping back and forth every minute | 🤖 | P1 |
| G3 | Tiny story | 5 posts/min | Label doesn't flicker on noise (judged against its own wobble) | 🤖 | P2 |
| G4 | Who's covered it: nobody | Archers | "No big outlet has posted this yet" | 🤖 | P1 |
| G5 | Who's covered it: an outlet posted | Insert a fake Reuters post (replay database), then delete it | Shows Reuters, its time and a link; the alert line names it | 🤖 | P1 |
| G6 | Outlet posted **before** the story | Outlet post 2 h earlier | Counted (looks back 3 h) | 🤖 | P2 |
| G7 | Word inside another word | "lights" vs "spotlights" | No false match | 🤖 | P2 |
| G8 | Hashtag vs spaced words | "#NorthernLights" vs "northern lights" | Both match | 🤖 | P2 |
| G9 | Copy briefing button | Click it | Text copied, with title, one line, first post, outlets and link | 🤖 | P2 |
| G10 | Charts | Open a briefing | Chart draws; "busiest HH:MM" correct | 🤖 | P2 |

## H. Website: home page and briefing page

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| H1 | Live with stories | Live site | Stories under "Breaking now", finished ones under "Earlier today" | 🤖 | P1 |
| H2 | Warming up | Right after a restart | "Peak is learning what normal looks like" | 🤖 | P1 |
| H3 | Peak stopped (laptop off) | Stop Peak for 3 min | Badge "Offline" and "Peak is paused… last read at…" | 🤖 | P1 |
| H4 | Database unreachable | Wrong database address in local dev | "Can't reach Peak's database right now", retries | 🤖 | P1 |
| H5 | Replay view | `?replay=1` | Replay stories only, "Replay" badge | 🤖 | P1 |
| H6 | Only "sure" stories listed | Story at the 10% level | Not on the home page; its briefing still opens from an alert | 🤖 | P1 |
| H7 | Hidden story | Hidden by the AI or NSFW | Never listed; its link gives "not found" | 🤖 | P1 |
| H8 | Bad story link | `/t/nonsense` and `/t/<random valid id>` | Friendly "not found", no crash | 🤖 | P1 |
| H9 | New feature cards and big button | Desktop and phone | Cards show; the button goes to signup; clean on 375 px wide | 🤖 | P1 |
| H10 | Old `/join` link | Open it | Sends to signup | 🤖 | P3 |
| H11 | Auto-refresh | Leave it open 5 min | Updates every 10 s; keeps the last good data if one refresh fails | 🤖 | P2 |
| H12 | Slow phone network | Throttle to 3G | Loading skeletons, then content | 🤖 | P3 |
| H13 | Browsers | Chrome, Safari, phone Safari | Looks the same | 👤 | P2 |
| H14 | Text sizes and screen readers | Zoom 200%; read with VoiceOver | Still usable; buttons have names | 🤖 | P3 |
| H15 | Reduced motion | Turn on reduce motion | No animations | 🤖 | P3 |
| H16 | Honest wording | Read every sentence on the site | No claim Peak doesn't do (e.g. "predicts the peak") | 🤝 | P1 |

## I. Website feedback buttons (briefing page)

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| I1 | Useful / Not a story | Click each | "Thanks…" shown; saved with the story's junk signals | 🤖 | P1 |
| I2 | Clicked twice | Click again | One saved verdict per person per story (the latest one) | 🤖 | P2 |
| I3 | Bad request | Send a wrong id or kind to the API | Refused (400/404), nothing saved | 🤖 | P1 |
| I4 | Spam clicking | 200 requests | Doesn't break the site (no rate limit exists yet: recorded as a finding) | 🤖 | P2 |

## J. Accounts: sign up, log in, log out

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| J1 | Sign up | Name, email, password | Lands on "Your alerts"; password stored scrambled (scrypt), never plain | 🤖 | P1 |
| J2 | Short password | 5 characters | Blocked with a clear message | 🤖 | P1 |
| J3 | Bad email | "abc" | Blocked | 🤖 | P1 |
| J4 | Email already used | Sign up twice | "There's already an account… Log in instead" | 🤖 | P1 |
| J5 | Capital letters in email | Log in as `Test@…` | Works (emails are not case-sensitive) | 🤖 | P1 |
| J6 | Wrong password | Log in | "Wrong email or password" (doesn't reveal which) | 🤖 | P1 |
| J7 | Email not registered | Log in | Same message as J6 | 🤖 | P1 |
| J8 | Log out | Click Log out | Back home; /account sends you to login; the old cookie no longer works | 🤖 | P1 |
| J9 | Already logged in | Open /signup or /login | Sent straight to /account | 🤖 | P2 |
| J10 | Not logged in | Open /account | Sent to /login | 🤖 | P1 |
| J11 | Stays logged in | Close and reopen the browser | Still logged in (30 days) | 🤖 | P2 |
| J12 | Expired login | Set the session expiry to the past | Treated as logged out | 🤖 | P2 |
| J13 | Stolen database | Look at the sessions collection | Only hashes of login tokens are stored, so they can't be reused | 🤖 | P1 |
| J14 | Cookie safety | Inspect the cookie on the live site | httpOnly, Secure, SameSite=Lax | 🤖 | P1 |
| J15 | Google button while it's switched off | Click it | Back to login: "Google sign-in isn't switched on yet" | 🤖 | P2 |
| J16 | Google sign-in (after you create keys) | Full Google flow | Account made or linked to the same email; lands on /account | 👤 | P2 |
| J17 | Google with a tampered return | Wrong `state` | Refused | 🤖 | P1 |
| J18 | Password-guessing | 100 wrong passwords in a row | Still answers (no lock-out yet: recorded as a finding) | 🤖 | P2 |
| J19 | Forgot password | Look for a reset | Doesn't exist yet (known gap, recorded) | 🤖 | P3 |
| J20 | Very long or odd input | 10,000-character name, emoji, HTML in name | Trimmed or refused; nothing breaks; HTML shown as text, never run | 🤖 | P1 |

## K. Account settings page

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| K1 | Slider | Move to More, Everything, back | Saved each time; the description changes; survives a reload | 🤖 | P1 |
| K2 | Slider by keyboard | Arrow keys | Same as K1 | 🤖 | P2 |
| K3 | Add a topic | "UK politics" | Chip appears; saved | 🤖 | P1 |
| K4 | Duplicate topic, any case | "uk politics" again | Not added twice | 🤖 | P2 |
| K5 | Empty or 200-character topic | Submit | Empty refused; long one cut to 60 | 🤖 | P2 |
| K6 | 21st topic | Add 21 | "That's the most topics you can follow (20)" | 🤖 | P3 |
| K7 | Remove a topic | Tap ✕ | Gone; the others keep their learned data | 🤖 | P1 |
| K8 | Add an outlet | `bbcnewsnight.bsky.social`, `@handle`, full bsky.app link | All three work; shows "BBC Newsnight" | 🤖 | P1 |
| K9 | Outlet doesn't exist | Made-up handle | "Couldn't find that Bluesky account…" | 🤖 | P1 |
| K10 | Outlet added twice | Same handle | Not duplicated | 🤖 | P2 |
| K11 | Live Peak picks up a new outlet | Add one | Within 60 s, the log says "now watching 19 outlets" | 🤖 | P1 |
| K12 | Bluesky lookup down | Block the lookup | Clear error, nothing saved | 🤖 | P3 |
| K13 | Changing settings without logging in | Call the API with no cookie | "Log in first" (401) | 🤖 | P1 |
| K14 | Changing someone else's settings | Two test accounts; try to edit B as A | Impossible (only your own account) | 🤖 | P1 |
| K15 | Two tabs at once | Change the slider in one tab, a topic in the other | Both saved, neither undoes the other | 🤖 | P2 |

## L. Connecting Telegram (QR code)

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| L1 | Connect on a computer | Click Connect, scan the QR with your phone, tap Start | Bot says "✅ Connected to your Peak account"; the page flips to "Connected as …" by itself within about 3 s | 👤 | P1 |
| L2 | Connect on a phone | "Open Telegram" link | Same as L1 | 👤 | P1 |
| L3 | Link older than 30 min | Expire the code, then Start | "That connect link has expired…"; still follows with default settings | 🤖 | P1 |
| L4 | Link used twice | Second phone uses the same link | Refused the second time (one-time code) | 🤖 | P1 |
| L5 | Fake or guessed code | `/start abc` | Treated as expired; no account linked | 🤖 | P1 |
| L6 | Same Telegram on two accounts | Connect chat X to A, then to B | Only B is linked; A shows "not connected" | 🤖 | P1 |
| L7 | New phone | Connect a different chat to the same account | Old chat stops getting alerts | 🤖 | P2 |
| L8 | Disconnect on the website | Click Disconnect, confirm | Alerts stop; the page offers Connect again | 🤖 | P1 |
| L9 | /stop in Telegram | Send /stop | Alerts stop; the website shows "not connected" | 🤖 | P1 |
| L10 | /start with no account | Plain Start | Follows with defaults (sure stories, every topic) | 🤖 | P1 |

## M. The Telegram bot

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| M1 | /help | Send it | Welcome message with the account page link | 🤖 | P2 |
| M2 | Old setting commands | /sensitivity, /beat, /outlet… | Points to the website settings | 🤖 | P2 |
| M3 | Gibberish | "hello" | "I didn't get that. /help…" | 🤖 | P3 |
| M4 | Not following yet | Message before /start | "Send /start first." | 🤖 | P3 |
| M5 | Command menu | Tap "/" in Telegram | Shows settings, help, stop | 👤 | P3 |
| M6 | Tap speed | Tap Useful on the phone | Thank-you reply within about 5 s | 👤 | P1 |
| M7 | Old buttons on old messages | Tap a button from before the update | Spinner stops; nothing breaks | 👤 | P3 |
| M8 | Bot blocked by a user | Fake chat that refuses messages | Others still get alerts; error logged | 🤖 | P1 |
| M9 | Telegram down | Point the bot at a dead address | Peak keeps spotting; alerts resume later; nothing crashes | 🤖 | P1 |
| M10 | Polling after a restart | Restart while taps are waiting | Queued taps handled, none lost or doubled | 🤖 | P2 |

## N. Alerts: who gets what

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| N1 | Real alert end to end | Archers replay, your phone connected | One alert: RISING NOW, category, title, one line, time, outlet line, Open briefing button, Useful / Not a story | 👤 | P1 |
| N2 | Open briefing button | Tap it | The right briefing opens (with replay=1 during replays) | 👤 | P1 |
| N3 | Sensitivity | Followers on 1%, 10%, 25%; stories at each level | Each gets only their level and stricter | 🤖 | P1 |
| N4 | Topic matches | Topic "radio dramas and soaps", Archers story | Sent, saying "your beat: radio dramas and soaps" | 🤖 | P1 |
| N5 | Topic doesn't match | "UK politics", Archers | Not sent ("not their beat") | 🤖 | P1 |
| N6 | Several topics | Best-scoring topic named | Highest score wins | 🤖 | P2 |
| N7 | No topics | Everything at their level | Sent | 🤖 | P1 |
| N8 | Own outlets in the alert | Account with BBC Newsnight | "Not yet by your outlets: BBC Newsnight" | 🤖 | P2 |
| N9 | Campaign warning in the alert | Campaign story | ⚠️ line present | 🤖 | P2 |
| N10 | Never twice | Story updated, merged, Peak restarted | One alert per story per person | 🤖 | P1 |
| N11 | No old alerts after a restart | Restart with 2-hour-old stories | Nothing old sent (30-minute window) | 🤖 | P1 |
| N12 | Hidden or junk stories | Junk or hidden | Never alerted | 🤖 | P1 |
| N13 | Many followers | 50 fake followers | All sent, within Telegram's speed limit (about 30/s) | 🤖 | P2 |
| N14 | Replays and followers | During a replay | Followers get replay alerts (current behaviour): decide if wanted | 🤝 | P2 |

## O. Topic matching and learning

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| O1 | Labelled test | `experiments/rerank_test.py` | AUC about 0.99; caught 17/18 with 2 wrong (leave-one-out) | 🤖 | P1 |
| O2 | Fresh labelled test | 6 **new** real stories from recent live data, labelled by you | Honest accuracy on stories the cut-off never saw | 🤝 | P1 |
| O3 | Scores saved | Check the story | `topic_scores` cached; no second Voyage call for the same topic | 🤖 | P2 |
| O4 | Voyage unreachable | Wrong key in a test | Falls back to embeddings, then to words; alerts still go out | 🤖 | P1 |
| O5 | Rate limit (3 a minute) | 10 topics on one story | Waits its turn; logs it; still sends; measure the delay | 🤖 | P1 |
| O6 | Personal cut-off | 6 Useful + 6 Not my beat taps | Cut-off moves to fit them (logistic regression) | 🤖 | P1 |
| O7 | Too few taps | 3 taps | Stays at 0.45 | 🤖 | P2 |
| O8 | Contradictory taps | Useful on low scores, Not my beat on high | Ignored (keeps 0.45), as designed | 🤖 | P3 |
| O9 | Taps on stories sent without a topic | Useful on a no-topic alert | Junk-filter label only; no topic learning | 🤖 | P2 |

## P. Replays and recording

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| P1 | Replay never touches live | Replay while live runs | Live data unchanged | 🤖 | P1 |
| P2 | Replay speed | Default 30x | Skips to the spike, slows for it, speeds after | 🤖 | P2 |
| P3 | Replay finishes | Wait for the end | "replay finished", page stays up | 🤖 | P2 |
| P4 | Live recording | Check `data/raw_YYYYMMDD.jsonl` | Growing, one post per line | 🤖 | P2 |
| P5 | Clip saving | After a live story finishes | A clip appears in `data/clips` | 🤖 | P3 |
| P6 | Disk space | Check how fast raw files grow | Recorded per day; warn if under 5 GB free | 🤖 | P2 |

## Q. Free-tier limits (must stay £0)

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| Q1 | MongoDB size | Check storage | Well under 512 MB; old data expires (posts 3 days) | 🤖 | P1 |
| Q2 | Groq usage | 24 h count | Under the daily limit | 🤖 | P1 |
| Q3 | Voyage usage | 24 h count | Under the free tokens; never over 3 calls a minute | 🤖 | P1 |
| Q4 | Vercel | Function calls and bandwidth | Within hobby limits | 🤖 | P2 |
| Q5 | Telegram | Free | No limits hit | 🤖 | P3 |

## R. Security and privacy

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| R1 | Secrets | Search the repo and the website's files | No keys in git, in the site's code or in logs | 🤖 | P1 |
| R2 | What /api/me reveals | Call it | Never the password hash, login token or link code | 🤖 | P1 |
| R3 | Database injection | Send `{"$gt": ""}` as email or password | Refused | 🤖 | P1 |
| R4 | Script in a topic or name | `<script>` as a topic | Shown as text, never run (website and Telegram) | 🤖 | P1 |
| R5 | Cross-site request | A form on another site posting to /api/me | Blocked by SameSite cookies | 🤖 | P2 |
| R6 | Other people's data | Guess another user's id | No route exposes it | 🤖 | P1 |
| R7 | Telegram link codes | Random 18 bytes, expire in 30 min, one use | Can't be guessed or reused | 🤖 | P1 |
| R8 | Deleting your account | Look for it | Doesn't exist yet (GDPR gap, recorded) | 🤖 | P2 |

## S. Failures and recovery

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| S1 | Database drops mid-run | Block MongoDB for 1 min | Worker retries; no crash; catches up | 🤖 | P1 |
| S2 | Worker crashes | Kill the worker process | `run.sh` stops the dashboard too; the site shows Offline within 2.5 min | 🤖 | P1 |
| S3 | Restart in the middle of a story | Restart during the Archers replay | Story continues; no duplicate alert | 🤖 | P1 |
| S4 | Clock changes or time zones | London vs UTC times | All times shown in London time, correct in winter | 🤖 | P2 |
| S5 | Midnight | Run across 00:00 | New raw file, nothing lost | 🤖 | P3 |
| S6 | Vercel cold start | First visit after idle | Page loads within about 5 s | 🤖 | P3 |

## T. Demo-day run-through (Tuesday)

| ID | Situation | What I do | Should happen | Who | P |
|---|---|---|---|---|---|
| T1 | Full judge journey | Phone: home → Get alerts free → sign up → connect Telegram → set topic → replay → alert → Open briefing → Useful | Smooth, under 2 minutes, no confusing step | 👤 | P1 |
| T2 | Venue Wi-Fi | Phone hotspot | Live still works | 👤 | P1 |
| T3 | Nothing breaking live | Quiet moment | Replay ready as plan B | 🤝 | P1 |
| T4 | Laptop battery | 2 hours on battery | Peak keeps running | 👤 | P2 |

---

## Known gaps (already found while writing this plan)

These are not tested yet; they're listed so nothing is hidden.
1. No password reset.
2. No account deletion.
3. No limit on login attempts.
4. No rate limit on the feedback buttons.
5. Followers get alerts from replays too.
6. A word flagged once isn't flagged again later in the same run.
7. The topic cut-off was chosen on only 18 labelled pairs (O2 fixes that).
8. Voyage's 3-a-minute limit could delay topic alerts with many journalists.
9. Live Peak runs on your laptop, so the site shows "Offline" when it sleeps.

## How results will be reported

One table: **ID · pass / fail / couldn't test · what happened · log or screenshot**. Then a short list of failures in plain English, ranked by how much they'd hurt on Tuesday, for us to decide on together.
