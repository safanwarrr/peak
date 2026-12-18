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
is on a schedule, so it's junk."""
import json
import os
import re
from collections import Counter
from datetime import timedelta

import numpy as np

LABELS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "junk_labels.json")
HIDE_ABOVE = 0.9         # hide only when this sure it's junk (hiding real news is the costly mistake)
WARN_ABOVE = 0.75        # shown, with a "possible bots" warning (real stories scored <= 0.73, leftover junk mostly 0.8-0.9)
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


def clock_hours(db, term, minute, hours=6):
    """Earlier hours (up to 6, what the database keeps) where the word had >= 3 posts at about this time."""
    hits = 0
    for h in range(1, hours + 1):
        at = minute - timedelta(hours=h)
        if db.term_counts.find_one({"term": term, "minute": {"$gte": at - timedelta(minutes=1),
                                                             "$lte": at + timedelta(minutes=1)}, "count": {"$gte": 3}}):
            hits += 1
    return hits


def shared_share(posts):
    """Share of posts that are near-copies carrying a link, counted once per account: people passing on an article."""
    sets = [_words(p["text"]) for p in posts]
    accts = set()
    for i, a in enumerate(sets):
        if a and (posts[i].get("link") or URL.search(posts[i]["text"])) and \
                any(j != i and b and len(a & b) / len(a | b) >= 0.6 for j, b in enumerate(sets)):
            accts.add(posts[i]["did"])
    return len(accts) / max(1, len(posts))


def features(posts, clock):
    """posts: [{did, text, link}] for the word in the last few minutes."""
    return {"copy": round(copy_share([p["text"] for p in posts]), 3),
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
        if p > HIDE_ABOVE:
            reasons = [r for r, on in (("copy-paste posts", f["copy"] >= 0.5), ("the same accounts posting it again and again", f["voices"] >= 0.5),
                                       ("posts on a schedule", f["clock"] >= 3), ("hashtag spam", f.get("hashtags", 0) >= 8)) if on] or ["looks automated"]
            return {"junk": True, "p_junk": round(p, 3), "why": ", ".join(reasons), "by": self.how}
        # not sure enough to hide: shown, with a "possible bots" warning when it leans junk
        return {"junk": False, "p_junk": round(p, 3), "campaign": p > WARN_ABOVE, "by": self.how}
