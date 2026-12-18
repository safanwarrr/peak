"""Who's covered it yet: watches the official Bluesky accounts of big news outlets, and for each story
works out which of them have already posted about it (and when), so a journalist can see if it's still a scoop.

Only verified accounts are used. BBC News has no official Bluesky account, so it isn't on the list."""
import json
import os
import queue
import re
import threading
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

# handle -> short name shown to journalists (all checked as verified on Bluesky, Dec 2026)
OUTLETS = {
    "reuters.com": "Reuters", "apnews.com": "AP", "theguardian.com": "The Guardian", "news.sky.com": "Sky News",
    "channel4news.bsky.social": "Channel 4 News", "itvnews.bsky.social": "ITV News", "thetimes.com": "The Times",
    "the-independent.com": "The Independent", "financialtimes.com": "Financial Times",
    "telegraph.co.uk": "The Telegraph", "politico.eu": "Politico Europe", "economist.com": "The Economist",
    "nytimes.com": "New York Times", "washingtonpost.com": "Washington Post", "cnn.com": "CNN", "npr.org": "NPR",
    "bloomberg.com": "Bloomberg", "aljazeera.com": "Al Jazeera",
}
CACHE = "data/outlets.json"
LOOKBACK = timedelta(hours=3)   # an outlet post up to 3h before Peak spotted the story still counts


def outlet_dids():
    """{did: name}. Looks each handle up once on Bluesky, then keeps the answer in data/outlets.json."""
    cached = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    if set(cached.values()) >= set(OUTLETS.values()):
        return cached
    out = {}
    for handle, name in OUTLETS.items():
        try:
            url = "https://public.api.bsky.app/xrpc/com.atproto.identity.resolveHandle?handle=" + urllib.parse.quote(handle)
            with urllib.request.urlopen(url, timeout=8) as r:
                out[json.loads(r.read())["did"]] = name
        except Exception as e:
            print(f"[newsrooms] couldn't find {handle}: {type(e).__name__}")
    if out:
        os.makedirs("data", exist_ok=True)
        json.dump(out, open(CACHE, "w"), indent=1)
    return out or cached


def web_url(uri):
    did, _, rkey = uri.replace("at://", "").partition("/app.bsky.feed.post/")
    return f"https://bsky.app/profile/{did}/post/{rkey}"


class Recorder:
    """Saves outlet posts from the firehose to db.outlet_posts, on its own thread so the reader never waits."""

    def __init__(self, db, expire=True):
        self.default = outlet_dids()
        self.dids = dict(self.default)
        self.q = queue.Queue()
        threading.Thread(target=self._follow_custom, daemon=True).start()
        db.outlet_posts.create_index("time")
        if expire:
            db.outlet_posts.create_index("saved_at", expireAfterSeconds=3 * 24 * 3600)
        print(f"[newsrooms] watching {len(self.dids)} news outlets on Bluesky")
        threading.Thread(target=self._save, args=(db,), daemon=True).start()

    def see(self, post):
        name = self.dids.get(post["did"])
        if name:
            self.q.put({"_id": post["uri"], "outlet": name, "text": post["text"], "link": post.get("link") or "",
                        "time": datetime.fromtimestamp(post["time_us"] / 1e6, timezone.utc),
                        "saved_at": datetime.now(timezone.utc), "url": web_url(post["uri"])})

    def _follow_custom(self):
        """Every minute, also watch the outlets journalists added on their Peak account page."""
        import time
        import jetstream
        from db import get_db
        main = get_db()
        while True:
            try:
                extra = {o["did"]: o["name"] for s in main.telegram_subscribers.find({"outlets": {"$exists": True}}, {"outlets": 1})
                         for o in s.get("outlets", [])}
                extra.update({o["did"]: o["name"] for u in main.users.find({"settings.outlets.0": {"$exists": True}},
                                                                           {"settings.outlets": 1})
                              for o in u["settings"]["outlets"]})
                new = {**self.default, **extra}
                if set(new) != set(self.dids):
                    print(f"[newsrooms] now watching {len(new)} outlets ({len(extra)} added by journalists)")
                self.dids = new
                jetstream.KEEP_DIDS.update(new)
            except Exception as e:
                print(f"[newsrooms] couldn't read journalists' outlets: {e!r}")
            time.sleep(60)

    def _save(self, db):
        while True:
            doc = self.q.get()
            try:
                db.outlet_posts.replace_one({"_id": doc["_id"]}, doc, upsert=True)
                print(f"[newsrooms] {doc['outlet']}: {doc['text'][:70]!r}")
            except Exception as e:
                print(f"[newsrooms] save failed: {e!r}")


def _patterns(terms):
    """A regex per story word: '#thearchers' also matches 'the archers'; words match whole words only."""
    pats = []
    terms = [t.lower() for t in terms]
    phrases = [t for t in terms if " " in t]
    # 'lights' alone would match 'traffic lights': drop single words already inside a phrase
    terms = [t for t in terms if " " in t or not any(t in p.split() for p in phrases)]
    for t in terms:
        t = t.lower().lstrip("#")
        if len(t) < 4:
            continue
        pats.append(re.compile(r"\b" + r"\s*".join(map(re.escape, t.split())) + r"\b"))
        if " " not in t and len(t) >= 8:   # joined-up hashtag: allow spaces anywhere in it ('thearchers' -> 'the archers')
            pats.append(re.compile(r"\b" + r"\s?".join(map(re.escape, t)) + r"\b"))
    return pats


def coverage(db, trend):
    """Outlets that have posted about this story: [{outlet, time, text, url}], earliest first, one per outlet."""
    pats = _patterns(trend.get("terms") or [])
    if not pats:
        return []
    since = trend["created_at"] - LOOKBACK
    seen, out = set(), []
    for p in db.outlet_posts.find({"time": {"$gte": since}}).sort("time", 1):
        if p["outlet"] in seen:
            continue
        hay = (p["text"] + " " + p.get("link", "")).lower()
        if any(r.search(hay) for r in pats):
            seen.add(p["outlet"])
            out.append({"outlet": p["outlet"], "time": p["time"], "text": p["text"], "url": p["url"]})
    return out


def watch_coverage(db):
    """Every 30 s, write the latest coverage onto each open story, for the website to show."""
    import time
    while True:
        try:
            cutoff = datetime.now(timezone.utc) - timedelta(hours=8)
            status = db.status.find_one({"_id": "worker"}) or {}
            if status.get("minute"):
                cutoff = status["minute"] - timedelta(hours=8)
            for t in db.trends.find({"created_at": {"$gte": cutoff}, "hidden": False}):
                cov = coverage(db, t)
                if cov != t.get("coverage"):
                    db.trends.update_one({"_id": t["_id"]}, {"$set": {"coverage": cov}})
        except Exception as e:
            print(f"[newsrooms] coverage check failed: {e!r}")
        time.sleep(30)


def start(db, expire=True):
    rec = Recorder(db, expire)
    threading.Thread(target=watch_coverage, args=(db,), daemon=True).start()
    return rec


def summary_line(cov, own=()):
    """One line for the phone alert. own: names of the outlets this journalist added."""
    names = {c["outlet"] for c in cov}
    mine = [o for o in own if o not in names]
    if not cov:
        line = f"None of the {len(OUTLETS)} news outlets Peak watches (Reuters, AP, the Guardian…) has posted it yet."
    else:
        first = cov[0]
        line = f"Already posted by {first['outlet']}" + (f" and {len(cov) - 1} more" if len(cov) > 1 else "") + "."
    if mine:
        line += " Not yet by your outlets: " + ", ".join(mine) + "."
    return line


def resolve(handle):
    """A Bluesky handle -> (did, display name), or None."""
    handle = handle.strip().lstrip("@").lower()
    try:
        url = "https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor=" + urllib.parse.quote(handle)
        with urllib.request.urlopen(url, timeout=8) as r:
            d = json.loads(r.read(), strict=False)
        return d["did"], d.get("displayName") or d["handle"]
    except Exception:
        return None
