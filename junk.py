"""Junk filter, no AI: tells bots, copy-paste runs, spam and scheduled posts apart from people talking.

Five signals for each flagged word, from its posts in the last few minutes:
  copy      share of posts that are near-copies of another post (same words, numbers ignored)
  voices    share of posts from accounts posting the word again and again
  clock     earlier hours in which the same word also burst at the same minute past the hour (0-6)
  shared    share of posts that are near-copies carrying a link, from different accounts: people passing on
            the same article. Bots copy too, but rarely from many accounts with a news link. (Added after the
            old filter binned the Alex Pretti murder-charge story because many people shared one headline.)
  hashtags  hashtags per post (spam stuffs 15-20)

Logistic regression, trained on 163 flags from the recordings labelled by reading their posts (junk_labels.json),
plus journalists' "Not a story" / "Useful" votes (logged-in or Telegram only). Leave-one-out on the 163: all 46
real stories kept (the old mixture model kept 5 of the first 10; it also binned the Luigi Mangione sentencing),
89 of 117 junk removed (much of the rest is porn spam, which the adult-content check hides). Before retraining,
the 97-flag model was tested on the unseen 18 Dec evening: 36/36 real kept, 65/68 junk hidden.

The hide rule is cost-sensitive (Bayes decision theory): hiding real news costs far more than showing a bot, so a
story is hidden only when P(junk) > 0.9 (worth it if hiding a real story is 9x worse). Between 0.75 and 0.9 it is
shown with a "possible bots" warning. A word that bursts at the same time in at least half of the last 6 hours
is on a schedule, so it's junk.

Account reputation (Beta-Binomial): every account starts at Beta(0.5, 2) (probably human) and each flag its posts
appear in counts as junk (Peak hid it with P > 0.9, or a journalist voted "Not a story") or real (P < 0.5, or
"Useful"). If 30% or more of a flag's posts come from accounts that are more likely bots than not, it's junk.
Tested in time order on the 163 labelled flags (each flag only seeing earlier ones): with votes, junk hidden
102/117 (was 89), real stories lost 0; on Peak's own verdicts alone, 92/117. The clue never fired on a real story."""
import json
import os
import re
from collections import Counter
from datetime import timedelta

import numpy as np

LABELS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "junk_labels.json")
HIDE_ABOVE = 0.9         # hide only when this sure it's junk (hiding real news is the costly mistake)
WARN_ABOVE = 0.75        # shown, with a "possible bots" warning (real stories scored <= 0.73, leftover junk mostly 0.8-0.9)
REP_A, REP_B = 0.5, 2.0  # Beta prior for an account: mostly human
BOT_SHARE = 0.3          # this share of a flag's posts from known bot accounts makes it junk
C = 3.0                  # regularisation, chosen by leave-one-out on the labelled flags
URL = re.compile(r"\b(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})/", re.I)


def _words(text):
    return frozenset(re.sub(r"[0-9]+", "#", text.lower()).split())


def copy_share(texts):
    sets = [_words(t) for t in texts]
    dup = 0
    for i, a in enumerate(sets):
        if a and any(j != i and b and len(a & b) / len(a | b) >= 0.6 for j, b in enumerate(sets)):
            dup += 1
    return dup / max(1, len(sets))


def voices_share(dids):
    """Share of posts that come from an account that already posted the word (0 = every post a different account)."""
    return 1 - len(set(dids)) / max(1, len(dids))


def clock_from_counts(count_at, minute_no, hours=6):
    """Earlier hours (up to 6) in which the word SPIKED at about this minute past the hour: its count at this minute
    (+-1) was at least 3 and far above the 20 minutes around it (Poisson test, p < 0.01). count_at(minute number)
    gives the word's posts that minute. (Just having 3+ posts isn't enough: common words have that every minute.)"""
    from scipy.stats import poisson
    hits = 0
    for h in range(1, hours + 1):
        at = minute_no - 60 * h
        peak = max(count_at(at + k) for k in (-1, 0, 1))
        around = [count_at(at + k) for k in range(-10, 11) if abs(k) > 1]
        base = max(sum(around) / len(around), 0.5)
        if peak >= 3 and poisson.sf(peak - 1, base) < 0.01:
            hits += 1
    return hits


def clock_hours(db, term, minute, hours=6):
    """clock_from_counts() for a live flag, from the minute counts in the database."""
    since, until = minute - timedelta(hours=hours, minutes=11), minute - timedelta(minutes=49)
    c = {int(d["minute"].timestamp() // 60): d["count"]
         for d in db.term_counts.find({"term": term, "minute": {"$gte": since, "$lte": until}}, {"minute": 1, "count": 1})}
    return clock_from_counts(lambda k: c.get(k, 0), int(minute.timestamp() // 60), hours)


def shared_share(posts):
    """Share of posts that are near-copies carrying a link, counted once per account: people passing on an article."""
    sets = [_words(p["text"]) for p in posts]
    accts = set()
    for i, a in enumerate(sets):
        if a and (posts[i].get("link") or URL.search(posts[i]["text"])) and \
                any(j != i and b and len(a & b) / len(a | b) >= 0.6 for j, b in enumerate(sets)):
            accts.add(posts[i]["did"])
    return len(accts) / max(1, len(posts))


def bot_share(db, posts):
    """Share of posts from accounts whose reputation says bot more likely than not (db: the main database)."""
    if db is None or not posts:
        return 0.0
    dids = list({p["did"] for p in posts})
    bad = {d["_id"] for d in db.account_rep.find({"_id": {"$in": dids}})
           if (d.get("junk", 0) + REP_A) / (d.get("junk", 0) + d.get("real", 0) + REP_A + REP_B) > 0.5}
    return round(sum(p["did"] in bad for p in posts) / len(posts), 3)


def learn_accounts(db, dids, is_junk):
    """Add one junk (or real) flag to each account's reputation."""
    from pymongo import UpdateOne
    dids = list(set(dids))
    if db is not None and dids:
        db.account_rep.bulk_write([UpdateOne({"_id": d}, {"$inc": {"junk" if is_junk else "real": 1}}, upsert=True) for d in dids],
                                  ordered=False)


def learn_from_votes(db):
    """Journalists' "Not a story" / "Useful" votes on stories teach the reputations of the accounts behind them."""
    if db is None:
        return 0
    n = 0
    for f in db.feedback.find({"kind": {"$in": ["not_story", "useful"]}, "learn": {"$ne": False}, "rep_done": {"$ne": True},
                               "trend_id": {"$exists": True}}):
        t = db.trends.find_one({"_id": f["trend_id"]}, {"accounts": 1})
        if t and t.get("accounts"):
            learn_accounts(db, t["accounts"], f["kind"] == "not_story"); n += 1
        db.feedback.update_one({"_id": f["_id"]}, {"$set": {"rep_done": True}})
    return n


def features(posts, clock, bots=0.0):
    """posts: [{did, text, link}] for the word in the last few minutes; bots: bot_share() of them."""
    return {"bots": bots, "copy": round(copy_share([p["text"] for p in posts]), 3),
            "voices": round(voices_share([p["did"] for p in posts]), 3),
            "clock": int(clock),
            "shared": round(shared_share(posts), 3),
            "hashtags": round(sum(len(re.findall(r"#\w+", p["text"])) for p in posts) / max(1, len(posts)), 3)}


def _x(f):
    return [f["copy"], f["voices"], min(f["clock"], 6) / 6, f.get("shared", 0.0), min(f.get("hashtags", 0.0), 10) / 10]


class Judge:
    """Decides junk / real / possible bots. Re-learns from the labels and journalists' votes on each refresh."""

    def __init__(self, db=None):
        self.db = db
        self.refresh()

    def refresh(self):
        from sklearn.linear_model import LogisticRegression
        rows = json.load(open(LABELS_FILE))["rows"]
        X = [_x(r["features"]) for r in rows]
        y = [r["y_junk"] for r in rows]
        n_votes = 0
        if self.db is not None:
            from db import get_db   # journalists' verdicts always live in the main database
            fb = get_db().feedback.find({"kind": {"$in": ["not_story", "useful"]}, "features": {"$ne": None},
                                         "learn": {"$ne": False}})   # anonymous website votes don't teach it
            for f in fb:
                X.append(_x(f["features"])); y.append(int(f["kind"] == "not_story")); n_votes += 1
        self.lr = LogisticRegression(C=C, max_iter=5000).fit(np.array(X), np.array(y))
        self.how = f"logistic regression ({len(rows)} labelled flags" + (f" + {n_votes} journalist votes)" if n_votes else ")")
        return self

    def junk_probability(self, f):
        return float(self.lr.predict_proba(np.array([_x(f)]))[0, 1])

    def verdict(self, f):
        p = self.junk_probability(f)
        if f["clock"] >= 3:   # burst at this time in at least half of the last 6 hours: it runs on a schedule
            p = max(p, 0.99)
        if f.get("bots", 0) >= BOT_SHARE:   # mostly accounts Peak already knows as bots
            p = max(p, 0.99)
        if p > HIDE_ABOVE:
            reasons = [r for r, on in (("copy-paste posts", f["copy"] >= 0.5), ("the same accounts posting it again and again", f["voices"] >= 0.5),
                                       ("posts on a schedule", f["clock"] >= 3), ("hashtag spam", f.get("hashtags", 0) >= 8),
                                       ("accounts already known as bots", f.get("bots", 0) >= BOT_SHARE)) if on] or ["looks automated"]
            return {"junk": True, "p_junk": round(p, 3), "why": ", ".join(reasons), "by": self.how}
        # not sure enough to hide: shown, with a "possible bots" warning when it leans junk
        return {"junk": False, "p_junk": round(p, 3), "campaign": p > WARN_ABOVE, "by": self.how}
