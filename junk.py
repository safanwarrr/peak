"""Junk filter, no AI: tells bots, copy-paste runs and scheduled posts apart from real stories.

Three signals for each flagged word, from its posts in the last few minutes:
  copy   share of posts that are near-copies of another post (same words, numbers ignored)
  voices share of posts from accounts posting the word again and again
  clock  earlier hours in which the same word also burst at the same minute past the hour (0-6)

No cut-offs fixed by us:
  1. A two-group Gaussian mixture model finds the natural split between junk and real in these signals,
     re-fitted on every flag Peak has scored (seeded with the 59 flags from the recorded hours).
  2. Once journalists have pressed "Not a story" / "Useful" enough times, logistic regression trained on
     their verdicts takes over.
A word that bursts at the same time in at least half of the last 6 hours is on a schedule, so it's junk.
A story that isn't junk but has even a 1-in-100 chance of belonging to the copy-paste group is still shown,
with a "possible coordinated campaign" warning."""
import json
import os
import re
from collections import Counter
from datetime import timedelta

import numpy as np

SEED_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "junk_seed.json")
MIN_FEEDBACK = 20        # verdicts needed (at least 5 of each kind) before journalists' feedback takes over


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


def features(posts, clock):
    """posts: [{did, text}] for the word in the last few minutes."""
    return {"copy": round(copy_share([p["text"] for p in posts]), 3),
            "voices": round(voices_share([p["did"] for p in posts]), 3),
            "clock": int(clock)}


def _x(f):
    return [f["copy"], f["voices"], min(f["clock"], 6) / 6]


class Judge:
    """Decides junk / real / possible campaign. Re-learns from the database each time it's asked to refresh."""

    def __init__(self, db=None):
        self.db = db
        self.how = "tested cut-offs"
        self.gmm = self.lr = None
        self.refresh()

    def refresh(self):
        rows = json.load(open(SEED_FILE)) if os.path.exists(SEED_FILE) else []
        if self.db is not None:
            rows += [r["features"] for r in self.db.junk_scores.find({}, {"features": 1})]
        if len(rows) >= 20:
            from sklearn.mixture import GaussianMixture
            X = np.array([_x(r) for r in rows])
            g = GaussianMixture(2, covariance_type="diag", random_state=0, reg_covar=1e-3).fit(X)
            self.junk_c = int(np.argmax(g.means_[:, 0]))          # the group with more copy-paste is junk
            self.gmm, self.how = g, f"mixture model ({len(rows)} stories)"
        if self.db is not None:
            from db import get_db   # journalists' verdicts always live in the main database
            fb = list(get_db().feedback.find({"kind": {"$in": ["not_story", "useful"]}, "features": {"$ne": None},
                                              "learn": {"$ne": False}}))   # anonymous website votes don't teach it
            n_junk = sum(f["kind"] == "not_story" for f in fb)
            if len(fb) >= MIN_FEEDBACK and min(n_junk, len(fb) - n_junk) >= 5:
                from sklearn.linear_model import LogisticRegression
                X = np.array([_x(f["features"]) for f in fb])
                y = np.array([f["kind"] == "not_story" for f in fb])
                self.lr, self.how = LogisticRegression().fit(X, y), f"journalists' feedback ({len(fb)} verdicts)"
        return self

    def junk_probability(self, f):
        x = np.array([_x(f)])
        if self.lr is not None:
            return float(self.lr.predict_proba(x)[0, 1])
        if self.gmm is not None:
            return float(self.gmm.predict_proba(x)[0, self.junk_c])
        return 1.0 if (f["copy"] >= 0.5 or f["voices"] >= 0.5 or f["clock"] >= 2) else 0.0

    def verdict(self, f):
        p = self.junk_probability(f)
        if f["clock"] >= 3:   # burst at this time in at least half of the last 6 hours: it runs on a schedule
            p = max(p, 0.99)
        if p > 0.5:
            reasons = [r for r, on in (("copy-paste posts", f["copy"] >= 0.5), ("the same accounts posting it again and again", f["voices"] >= 0.5),
                                       ("posts on a schedule", f["clock"] >= 3)) if on] or ["looks automated"]
            return {"junk": True, "p_junk": round(p, 3), "why": ", ".join(reasons), "by": self.how}
        # even a 1-in-100 chance of belonging to the copy-paste group earns a warning (the story is still shown)
        return {"junk": False, "p_junk": round(p, 3), "campaign": p > 0.01, "by": self.how}
