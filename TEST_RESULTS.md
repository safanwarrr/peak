# Peak test results: Fri 18 Dec 2026

**What "the last 24 hours" really contains.** Peak recorded from **05:54 to 15:23 today**: 9½ hours and 553,352 English posts. The laptop wasn't recording between 21:09 on 15 Dec and 05:54 today.
To get more stories, I also ran the same tests on the **15 Dec** recording (02:24–21:08), which holds the only real breaking stories we have on file.

**How it was tested**
- Offline replays used Peak's real counter, spotting maths and junk filter, with no database and no AI. The scripts are `experiments/day_test.py` and `experiments/missed_test.py`.
- The website and accounts were tested against the local site with throwaway `@example.test` accounts, now deleted.
- Telegram was tested with fake chats, recording every message instead of sending it (`experiments/alerts_sim.py`). Your real follower was set aside during the test and put back.
- Topic matching was tested on 29 real headlines from today (`experiments/topics_fresh_test.py`).
- Nothing was sent to your phone. Live Peak was not stopped or changed.

**Caveat on labels.** I decided what counts as a "real story" by reading the posts and checking whether news outlets reported it. It's one person's judgement on a small sample.

---

## 1. Accuracy: the headline numbers

| What | Result | Verdict |
|---|---|---|
| Flags on 18 Dec (9½ h) | 33 flags. 24 marked junk, all of them correctly (arXiv bots, weather bots, market-report spam). 9 kept, and **none were real news**: 8 porn hashtags and 1 arXiv bot. | ⚠️ |
| Flags on 15 Dec (18¾ h) | 23 flags, 19 marked junk. 4 kept: The Archers ✅, Bluesky's new edit button ✅ (2 words), "morning" ❌ | ⚠️ |
| Real stories Peak **flagged** in both days | 3: The Archers, the Bluesky edit button, and the Alex Pretti murder charge | |
| Real stories Peak **kept** | **2 of 3.** The Alex Pretti story was **thrown away as junk** ❌ | ❌ |
| Real stories **missed** on 18 Dec (in the news and growing on Bluesky, but never flagged) | House of Lords abolition plan (13× rise over 4 h), 7.2 earthquake in Japan (7× in 15 min), Epstein veto override (3× over 9 h) | ❌ |
| Known clip: The Archers | Flagged 19:04 at the 1% level and kept; busiest moment 2 min later | ✅ |
| Topic matching on 29 fresh headlines × 17 topics | Ranks right above wrong 98.5% of the time (AUC 0.985, was 0.994 on the old test). At the 0.45 cut: 24 of 26 caught, 10 wrong out of 454 | ✅/⚠️ |

**In one line:** the junk filter is very good at removing bots, but it also removed the one big real story. Spotting only catches stories that explode in a single word, so slow-building or spread-out stories are missed.

---

## 2. Every test, by area

Results: ✅ pass · ❌ fail · ⚠️ works but with a weakness · ⏭️ not tested (and why)

### A. Starting and stopping
| ID | Result | What happened |
|---|---|---|
| A1 | ✅ | Live log: 18 outlets, warming up, about 27 posts/s, lag 0.2 s |
| A2 | ✅ | "Missing .env: copy .env.example…" |
| A3 | ⚠️ | Bad MongoDB, Groq or Voyage key: preflight names the broken service in plain words. **A bad Telegram key isn't checked at all**: alerts would silently stop. |
| A4 | ✅ | "Port 8501 is already in use…" |
| A5 | ✅ | "Replay file not found" plus the list of clips |
| A6 | ⏭️ | Would stop your live Peak; checked by reading `run.sh` (it kills the worker, dashboard and grader) |
| A7 | ⏭️ | Not re-run today; it passed overnight on 15 Dec |
| A8 | ✅ | "Unknown option: --banana" |
| A9 | ❌ | Nothing stops two Peaks running against the same bot. Both would read Telegram (Telegram then refuses one) and both would send alerts, so people get **doubles**. Found by reading the code; not run, so live Peak wasn't disturbed. |

### B. Reading Bluesky
| ID | Result | What happened |
|---|---|---|
| B1 | ✅ | 822 posts/min median today; lag 0.2 s |
| B2–B5 | ✅ | French, untagged, deleted, empty and non-post messages are dropped. Untagged outlet posts are kept for coverage but not counted. |
| B6 | ⚠️ | One broken message drops the whole connection and reconnects (about 1 s lost). Rare. |
| B7–B9 | ⏭️ | Need Wi-Fi off or laptop sleep (👤). The code reconnects with growing waits. |
| B10 | ✅ | 553k real posts (emoji, other alphabets, huge posts): 0 crashes, 0 bad lines |
| B11 | ✅ | Shared article headline kept |

### C. Spotting
| ID | Result | What happened |
|---|---|---|
| C1 | ✅ | No flags in the first 15 minutes |
| C2 | ✅ | The Archers flagged at 19:04, 1% level |
| C3 | ⚠️ | The SIMULATED Northern Lights clip: 5 flags, all junk. Expected, because it's built from copied posts. |
| C4 | ⚠️ | "morning" flagged at 1% when America woke up (15 Dec 14:49) |
| C5 | ✅ | 33 flags in 9½ h and 23 in 18¾ h: 3–4 an hour before the junk filter, down to about 0.5 an hour after it |
| C6–C8 | ✅ | No single-minute blips or brand-new 2-post words were flagged in 832 minutes |
| C11 | ✅ | Every flag has a level. 25% flags are rare (1 in 56). |
| C12 | ✅ | Code skips flags nobody wants before any AI is used |
| C13 | ✅ | One minute of maths: median 0.17 s, worst 0.33 s, with 131,000 words tracked |
| **Recall** | ❌ | 3 real stories missed today (section 3) |

### D. Junk filter
| ID | Result | What happened |
|---|---|---|
| D1, D3 | ✅ | Weather bots (iembot, area forecasts, climate reports), arXiv author lists and market-report spam were all caught. 24/24 junk verdicts correct today. |
| D2 | ✅ | The Archers kept |
| **D-real** | ❌ | **Alex Pretti murder charge (15 Dec 19:52) marked JUNK**, "looks automated", on 4 of its words. People shared the same AP/NYT headline, so 47% of posts looked like copies, yet they came from many different accounts (voices 0.10). |
| D-porn | ❌ | 8 porn-spam hashtags (08:47 today) passed as "real" (copy 0.0, because each post had different hashtags). The AI caught it later and hid it (live Peak did the same today), but that cost an AI call and relied on the AI. |
| D-arxiv | ❌ | "reasoning" (arXiv author bot, same accounts 59%) kept at the 10% level |
| D6 | ✅ | A single post is judged without a crash |
| D7/D8 | ✅ | By code and the fake-tap test: stays on the mixture model below 20 verdicts |
| Feedback poisoning | ⚠️ | Website "Useful / Not a story" votes need no login. Locally, a faked network address let one person cast 3 votes (deleted afterwards). On Vercel the address is the real one, so this needs many devices, but 20 votes would retrain the junk filter. |

### E. AI explanations
| ID | Result | What happened |
|---|---|---|
| E1 | ✅ | Archers: "The Archers buzz", entertainment |
| E2/E3 | ✅ | Today's porn story was hidden by the AI ("LLM marked unsafe") |
| E2-gap | ⚠️ | The NSFW check only reads Bluesky's labels. Today's porn posts had none (0%) but tagged themselves #nsfw. |
| E4/E5 | ✅ | Wait times read correctly from Groq's errors (14m24s, 2h3m, 1.5s, none → 10 min) |
| E6 | ✅ | Bad AI replies: missing keys are hidden, an unknown category becomes "other", and "yes" instead of true counts as not safe (hidden) |
| E7 | ⏭️ | No new real stories were explained today |
| E8 | ✅ | 63 cached AI answers in total; well within limits |

### F. Grouping words
| ID | Result | What happened |
|---|---|---|
| F1 | ⚠️ | Offline (no grouping) one story makes 4–9 flags. Live grouped them: "Area Forecast Discussions" had 5 words in 1 story. |

### G. Briefing details
| ID | Result | What happened |
|---|---|---|
| G1 | ✅ | Archers first post at 18:50, with name, avatar and link |
| G4 | ✅ | "No big outlet has posted this yet" (Archers) |
| G7/G8 | ✅ | "lights" doesn't match "spotlights"; "#NorthernLights" matches "northern lights" |
| **G-acc** | ❌ | **False coverage:** the "Weather Forecast Details" story says "Politico Europe posted it" because a Politico post contained the word "details". Any single story word counts as a match. |
| G2, G9, G10 | ⏭️ | Passed in earlier sessions; no new real story today to re-check |

### H. Website
| ID | Result | What happened |
|---|---|---|
| H1 | ⚠️ | Live, "Nothing is breaking right now". "Earlier today" still shows the **weather-bot story** from before the junk filter existed. |
| H-rising | ⚠️ | The rising-words strip shows everyday words ("promises", "upon", "anyway"), which means nothing to a journalist |
| H8 | ⚠️ | `/t/nonsense` says "This story isn't available" ✅, but the badge says **"Offline"** while Peak is live |
| H9 | ✅ | Feature cards and button (checked yesterday on phone and desktop) |
| H10 | ✅ | `/join` → `/signup` |
| Live site | ✅ | All pages 200, about 0.27 s each |
| H13 | ⏭️ | Needs your iPhone (👤) |

### I–K. Accounts and settings (31 checks)
| ID | Result | What happened |
|---|---|---|
| J1–J4, J6–J8, J10 | ✅ | Bad email, short password, duplicate (any case), wrong password and unknown email all give the right messages. Logout kills the old cookie. |
| J5 | ⚠️ | An email with a space before or after it is **refused** at signup and login when sent to the API. In the browser, the email box removes the spaces first, so real users are fine. |
| J20 | ⚠️ | A 300-character password says "use at least 8 characters" (wrong message). A name with `<script>` shows as plain text ✅. **A long name with no spaces makes the account page scroll sideways on a phone.** |
| J13 | ✅ | The database stores only hashes of login tokens; passwords are stored as `scrypt$…` |
| J15/J17 | ✅ | Google off → "isn't switched on yet"; a tampered Google return is refused |
| J18 | ❌ | **No limit on password guesses:** 30 wrong tries in 2.9 s, all answered |
| J19 / R8 | ❌ | No password reset and no "delete my account" (known gaps) |
| K1–K15 | ✅ | Slider (invalid values refused), topics (duplicates blocked, 60-character limit, max 20), outlets (handle, @handle and full link all work; fake handle → error), and no editing without login or of another account |
| K8-note | ⚠️ | Adding the Guardian or AP is allowed though they're already in the 18 |
| R3 | ✅ | Database-injection attempts refused |
| R4 | ✅ | `<img onerror>` as a topic shows as text |
| R2 | ✅ | /api/me never shows the password hash, login token or link code |
| R7 | ✅ | Telegram codes: 18 random bytes, 30 min, one use |

### L–N. Telegram (25 checks with fake chats)
| ID | Result | What happened |
|---|---|---|
| L1, L3–L7, L9, L10 | ✅ | QR links the account; reused, made-up and expired codes are refused; one chat on two accounts leaves only the newest linked; a new phone replaces the old one; /stop unlinks the account |
| L1/L2 on a real phone | ⏭️ | 👤 (worked for you yesterday) |
| M1–M4 | ✅ | /help, old setting commands → website, gibberish, "Send /start first", `/HELP@peak_breaking_bot`, and stickers (no text) |
| M6 | ✅ | Thank-you reply sent at once (0.0 s in simulation) |
| M7b | ⚠️ | A button with a broken story id raises an error. The bot survives (the error is caught), but nothing is logged clearly. |
| M8 | ✅ | A chat that blocked the bot doesn't stop alerts to others |
| N1, N2, N4–N8 | ✅ | Alert layout, 3 buttons, briefing link, topic match "radio dramas and soaps" sent / "UK politics" skipped, own outlets named |
| N3 | ✅ | 1% story → all three levels; 10% → "More" and "Everything"; 25% → "Everything" only |
| **O-dup** | ❌ | **Tapping "Useful" 6 times on one alert saves 6 topic lessons.** One story can teach the topic cut-off as if it were 6 (Feedback itself is saved once ✅). |
| N13 | ⚠️ | No pause between messages; above about 30 followers per second, Telegram will refuse some |
| N14 | ⚠️ | Replays send alerts to real followers (by design for demos, but a real journalist would get replay stories) |

### Q. Free limits
| ID | Result | What happened |
|---|---|---|
| Q1 | ✅ | MongoDB 16 MB of 512 MB |
| Q2/Q3 | ✅ | Voyage and Groq within free limits. My topic test spaced its calls 21 s apart. |
| Q4 | ⏭️ | Needs your Vercel login |
| P6 | ✅ | 227 GB free; about 200 MB of recording per 10 hours |

### S. Failures
| ID | Result | What happened |
|---|---|---|
| S1 | ✅ | (Fri night, replay, phone alerts off) Database cut for 60 s mid-replay: every write retried with growing waits, no crash, all 79 minutes saved, the Pretti story explained once it came back |
| AI down | ✅ | AI and embedding keys broken: no crash, stories hidden as "AI unavailable", embeddings switched to the local model; with the AI back, the hidden story was explained. **Fixed:** a refused key was retried 9 times per story (~40 s wasted); now it stops at once |
| B7 | ✅ | Connection cut mid-stream: reconnected and resumed from the last post (Jetstream cursor), longest pause 0.4 s, 0 repeated posts. **Fixed:** before, every post written during a drop was lost |
| B8 | ✅ | Dead first server: skipped, next one used. **Fixed:** the only backup address was wrong; now Bluesky's 4 public servers |
| S2 | ✅ | **Fixed:** live Peak now restarts the worker by itself after a crash (supervise.sh: waits 10 s, 20 s, 40 s ... up to 5 min if it keeps crashing). Tested with a fake crashing worker: restarted twice, and Ctrl+C left nothing running |
| S3 | ⏭️ | Needs restarting live Peak mid-story |
| Found | ⚠️ | A story the AI can't make sense of is still shown ("Undetermined Trend: insufficient data") |

---

## 3. Why the real stories were missed (measured)

- **House of Lords** (UK, huge story): the word "lords" rose from about 1 a minute to 4–6 a minute **over 4 hours**. Peak's "usual level" for each word keeps learning, so it climbed with the story and never saw a surprise.
- **Japan 7.2 earthquake**: Bluesky posts jumped 8 → 53 per 15 min at 12:54. But they were spread over "earthquake" (1–6 a minute), "tsunami" (0–4) and "hokkaido" (0–4). No single word was big enough.
- **Epstein veto override**: it broke before recording started, then grew 3× slowly as America woke up.
- **Alex Pretti (15 Dec)**: flagged ✅, then **wrongly junked** (section 2, D-real).

---

## 4. Accuracy improvements (biggest first, each with a named method we can test on labelled data)

1. **Fix the junk filter throwing away real news.** Add a feature: "copies that share a news link from many different accounts" (real news) versus "templated copies with numbers swapped" (bots). Then train **logistic regression** on hand-labelled flags from all recordings (about 100), checked with **leave-one-out**. Target: keep Pretti and still drop all 43 bot flags. Decide with a **cost-sensitive rule (Bayes decision theory)**: hiding real news costs far more than showing a bot, so hide only when P(junk) is very high (e.g. > 0.9). Anything less certain is still shown, with a "possible bots" warning.
2. **Catch slow-building stories** (Lords, Epstein) with **CUSUM**, a control chart built for small, steady rises. Run it on each word's share of all posts, against a slow baseline (hours, not minutes). Test: does it catch Lords and Epstein today without flagging "morning"? Then confirm CUSUM's flags with **Bayesian online changepoint detection** (Adams & MacKay), which needs no assumed size of rise and gives the probability that a story has started. It's too slow to run on every word, so it only checks the words CUSUM flags.
3. **Catch stories spread over several words** (the earthquake) by adding up words that appear in the same posts (co-occurrence groups) before testing for surprise. Test on today's quake. Method: link words by **PMI**, find groups with **Leiden community detection**, then run the surprise test on each group's total. No Voyage calls, so it stays free. If it still misses stories, add a free local embedding model (**MiniLM**, runs on the laptop, no call limit).
4. **Self-tagged porn**: count #nsfw / #porn hashtags as NSFW, not only Bluesky's labels. That would have hidden all 8 of today's flags without an AI call. Better: a **Naive Bayes classifier** that learns adult words and hashtags from the posts Bluesky has already labelled (free training data from the stream), so new tags are caught too. Runs locally, free.
5. **Coverage matching**: require 2 story words, or weight words by how rare they are (**TF-IDF / BM25**), or use the reranker. That fixes "Politico Europe posted it". Chosen: **BM25** shortlists likely outlet posts, then the **cross-encoder reranker** (already used for topics) confirms each against the story's one-line summary. Scores are cached so each outlet post is checked once. Stories are rare, so this stays inside the free Voyage limit. The cut-off is chosen on labelled examples.
6. **Topic learning**: count one lesson per story per journalist (fixes the 6-taps bug). A repeat tap replaces the earlier answer, so a change of mind still counts. Plain bug fix, no algorithm needed.
7. **Rising-words strip**: only show words that passed the surprise test (**Benjamini–Hochberg**, at the loosest 25% level), ranked by **IDF** so filler words like "upon" sink. If none pass, show "All quiet".

## 5. Other improvements (not accuracy)

8. Stop double alerts in two layers: (a) **leader election with a lease**: Peak claims a lock record in the database, renews it every 30 s, and it expires after 90 s if Peak crashes; a second copy sends no alerts while the lock is held. (b) **Atomic claim per story**: check and mark "alerted" in one database operation (findOneAndUpdate), so even if the lock fails, only one copy can send each story.
9. Check the Telegram key at start (getMe → "FAIL Telegram" in preflight), and keep watching while running: after 3 refused Telegram calls in a row, the website shows "Alerts paused" until a call works again.
10. Limit password guesses with **exponential backoff** per (email, internet address) pair: each wrong guess doubles the wait (1 s, 2 s, 4 s…), stored in the database with automatic expiry. Not a hard lock-out, so nobody can lock a real journalist out on purpose.
11. Password reset: a one-time link (30 min) **sent by the Telegram bot** to the linked chat (free, no email service needed); email via Resend's free tier only for accounts without Telegram. "Delete my account" button, after you confirm: wipes the account, its logins, its Telegram link and its saved taps.
12. Trim spaces round emails on the server and normalise look-alike characters (Unicode NFKC, e.g. a full-width ＠); the long-password message becomes "Use at most 200 characters"; long names and topics wrap instead of pushing the page sideways.
13. Fix the "Offline" badge on unknown story links. The story API returns Peak's live status separately from the story, so a missing story no longer clears it.
14. Re-check every saved story with the current junk filter, and again whenever it's retrained; anything it now calls junk is **hidden, not deleted**, so a wrong call can be undone (fixes the weather-bot story).
15. Send alerts through a **token bucket** (30 sends a second, full speed until the tokens run out), shared across stories. If Telegram still says "slow down" (429), wait its retry_after and resend, so nobody misses an alert.
16. Website votes: the junk filter learns only from logged-in or Telegram votes, one per account per story; anonymous votes are saved for us to read only. Later, with many journalists: weight each voter by reliability with the **Dawid–Skene model**, so trolls count for almost nothing.
17. Replays alert only accounts marked "demo" (e.g. yours for the pitch), and every replay alert starts with "▶️ REPLAY", so real journalists never get an old story.

---

## 6. Topic matching on fresh headlines

29 real outlet headlines from today × 17 journalist topics = 480 pairs (26 right matches). The labels were written before scoring, and borderline pairs were left out. None of this was used to pick the 0.45 cut.

| | Result |
|---|---|
| AUC | **0.985** (it holds up on new data; 0.994 on the old 18-pair test) |
| At Peak's cut 0.45 | **24/26 caught, 10 wrong** (2% of wrong pairs get through; about 7 in 10 topic alerts are right) |
| Best cut on this data | 0.48: 22/26 caught, 5 wrong |
| Missed | "artificial intelligence" vs "FT People of the Year: Dario and Daniela Amodei" (0.32, because the headline never says AI); "sport" vs Ferrari F1 engineer leaving (0.41) |
| Wrong | Mostly sad stories matching broad topics: migrants drowning and a baby dying of cold in Gaza → "natural disasters" and "public health"; the coal mine blast → "public health"; the Crimea bridge → "Middle East conflict"; the Bank of Japan → "US politics" |

**Caveats:** these are bare headlines, while Peak scores its own one-line AI summary, which usually says more. The labels are mine.
**Improvement (named method):** the cut-off is one number for every topic, but broad topics ("natural disasters", "public health") score higher on everything. **Per-topic calibration** (Platt scaling per topic, from taps) or a slightly stricter start (0.48) would halve the wrong alerts and cost 2 of 26 catches. Each journalist's own cut-off already moves with their taps once they have 5 of each kind.
**Chosen:** **background normalisation**. When a topic is added, score it once against about 100 recent unrelated headlines (1 Voyage call), and only match stories that score unusually high for that topic (z-score / empirical p-value). Broad topics get a stricter bar from day one, and per-journalist **Platt scaling** fine-tunes it from taps.

## 7. Fixes built (Fri 18 Dec evening): what each scored

All tested on recordings (14, 15 and 18 Dec), with the method's settings chosen fairly (leave-one-out or another day).

| Fix | Method | Result | Status |
|---|---|---|---|
| Junk filter | Logistic regression on 97 labelled flags, new clues: a news link shared by many accounts, hashtag stuffing. Hide only if P(junk) > 0.9, "possible bots" warning above 0.75 | Real stories kept 10/10 (was 5/10, Alex Pretti was binned); junk removed 66/87 (was 78/87; most of the rest is porn spam, hidden by the next fix). **Unseen test, 18 Dec 16:15-23:30:** 36/36 real kept (incl. the Luigi Mangione sentencing, which the old filter binned live), 65/68 junk hidden. Retrained on all 163: leave-one-out 46/46 real kept, 89/117 junk hidden | **On** |
| Known bot accounts | Beta-Binomial reputation per account (junk/real flags its posts appeared in, from sure verdicts and journalists' votes); 30%+ of a flag's posts from known bots = junk. Seeded from the 163 labelled flags (234 accounts count as bots) | Time-order test (each flag sees only earlier ones): with votes 102/117 junk hidden (was 89), on its own verdicts 92/117; real stories lost 0, the clue never fired on a real story | **On** |
| Adult content | Naive Bayes learned from posts Bluesky labelled adult (15 Dec), tested on 18 Dec | All 9 porn-spam flags hidden (81-100% of their posts); real stories 0-2%; 0.6% of ordinary posts wrongly marked. Hidden before any AI call | **On** |
| Slow stories | Quasi-Poisson CUSUM on each word's share of posts + Bayesian online changepoint check + hour-of-day baseline | 18 Dec: House of Lords plan (from 09:23), Japan quake, Cuba, Zelda film, Martinez hire; 15 Dec: Pretti, edit button. Still noisy: Friday-only words ("happy friday", #letterboxdfriday) until a week is learned, so slow stories go to "More" (10%) followers only | **On (10% level)**; weekly rhythm (hour-of-week profile) added 18 Dec night, starts helping after a week of running |
| Stories split across words | PMI word graph + Louvain communities + group test | 173 groups a day, mostly spam; with sample splitting 33 a day and it lost the quake | **Off** (the slow detector catches the quake) |
| Coverage ("who reported it") | BM25, and BM25 + reranker, vs the old word rule, 24 labelled pairs | Old rule 20/24, 5 wrong; BM25 19/24, 8 wrong; BM25 + reranker 19/24, 5 wrong and costs Voyage calls | **Kept old rule** (its worst mistake, the weather-bot story, is now hidden by the junk filter) |
| Topics | Background normalisation (robust z-score against 100 unrelated headlines) | AUC 0.974 vs 0.985 raw; 18 caught 9 wrong vs 21 caught 8 wrong | **Kept raw score** + each journalist's own cut |
| Rising strip | Only words passing Benjamini-Hochberg this minute, rarest first, clock bots left out | "All quiet" 85% of minutes on 18 Dec; clock bots gone after their first 2 hours | **On** |
| Saved stories | Re-judged whenever the junk filter re-learns (hidden, never deleted) | The 2 weather-bot stories on the site are now hidden | **On** |
| Alerts, accounts, website | See sections 4-5 | Alerts sim 29/29; 31 account checks; tsc, eslint and build clean | **On** |

End-to-end check: 4 hours of 18 Dec replayed through the whole worker (phone alerts off): junk, adult and slow-rise paths all ran; no errors.

**Needs you:** restart live Peak (Ctrl+C, then `./run.sh`) so the Python changes take effect.

## 8. Overnight live check (Fri 23:42 to Sat 04:10, then Peak stopped: laptop or terminal, not a crash)

34 flags, all real US sport chat (BYU vs Indiana, NHL, the MLS Cup final, NBA). No bots overnight.
- Kept 32 of 34. **Bug found and fixed:** "pick" and "block" were binned as "posts on a schedule": the rule only asked
  whether the word had 3+ posts at this minute in earlier hours, which any common word has. Now it asks whether
  the word *spiked* at that minute compared with the 20 minutes around it (Poisson test, p < 0.01). Recomputed for all
  163 labelled flags: no real story trips it now, it catches 25 junk flags (was 23); leave-one-out still 46/46 real
  kept, 90/117 junk hidden (101/117 with journalists' votes teaching bot accounts).
- Vague stories ("Andersons Across Media", "Nick Mentions Surge", "Roy References Galore", "...various players named
  Cole"): **not vague at all** (Josh Anderson's hit, Nick Marsh out of bounds, Roy Wood on TOTP, Cole Caufield's goal).
  Cause: the post picker sent the AI the most *varied* posts, which pulled in other people with the same name.
  **Fixed:** kernel density + Maximal Marginal Relevance picks the heart of the burst. On the real stored posts of all
  30 live stories (real Groq calls): old picker 4 vague, new picker 0 vague, all 4 named correctly, other 26 still
  right (some more specific, e.g. "Gauld substituted off at halftime"); checked the one new claim (Taiwan: "Trump
  says Taiwan is China") is in the posts. Nothing needed hiding.

## 9. New stories stopped, Sun 20 Dec ~21:00 to Tue 22 Dec (found and fixed 22 Dec, 18:00)

- What happened: one short internet drop made Peak switch from Voyage to the backup model for good. That model needs its
  own search index, but the free cluster allows 3 and the 18 Dec failure test had left one in the replay database.
  Every new story then failed (175 failures logged). The feed itself kept running.
- Fixed: Voyage is retried after 2, 4 and 8 s; the backup index now exists in the live database; if Atlas ever refuses an
  index, the story still goes up (merging by shared posts only). Tested with Voyage dead and no index slot free
  (experiments/failure_voyage_test.py): Alex Pretti story shown and merged correctly.
- The 02:11 stop on 22 Dec: no crash logged; the laptop was restarted before 17:50 that day.

## 10. Full run-through by hand, Tue 22 Dec, 18:00 to 18:27

All passed: website on phone and laptop, bot /help, login and Telegram connect, alert level and topics saved and removed,
real Telegram alert received, briefing opened from it, "Useful" tap saved, laptop wifi switched off ~20 s (Peak
reconnected by itself, every minute counted). Story used: last night's Chelsea v Villa red card (recording, labelled
REPLAY), which the 20-22 Dec bug had hidden live. Fixed on the way: the Telegram connect box hid the QR code in narrow
computer windows. Note: --speed 0 replays send no phone alert (the recording's clock passes the 30-minute freshness limit); use --speed 12.
Not yet seen since the restart: a brand-new live story (none had spiked by 18:26).
