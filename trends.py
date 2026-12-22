"""Turns a flagged word into a trend: embed its posts, merge it into an existing live trend
if the posts are about the same thing (via $vectorSearch), then explain it."""
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
import numpy as np
import config
import junk

_judge = {"at": 0, "judge": None}
_main = {}


def _main_db():
    """The main database: account reputations live there, shared by live runs and replays."""
    if "db" not in _main:
        from db import get_db
        _main["db"] = get_db()
    return _main["db"]


def judge(db):
    """The junk judge, re-learned from the database every 30 minutes (new flags and new feedback)."""
    if time.time() - _judge["at"] > 1800:
        _judge["judge"], _judge["at"] = junk.Judge(db), time.time()
        try:
            n = junk.learn_from_votes(_main_db())
            if n:
                print(f"[trends] {n} journalist votes taught account reputations")
            recheck_saved(db, _judge["judge"])
        except Exception as e:
            print(f"[trends] re-checking saved stories failed: {e!r}")
    return _judge["judge"]


def recheck_saved(db, j, dry_run=False):
    """After the junk filter re-learns, saved stories from the last 2 days are judged again with the same clues
    they were first judged on. Any it is now sure are junk are hidden (never deleted: 'hidden_reason' says why,
    and the old verdict is kept)."""
    since = datetime.now(timezone.utc) - timedelta(days=2)
    changed = []
    for t in db.trends.find({"hidden": False, "created_at": {"$gte": since}, "junk_check.features": {"$exists": True}},
                            {"terms": 1, "junk_check": 1}):
        v = j.verdict(t["junk_check"]["features"])
        if v["junk"]:
            changed.append((t["terms"][:3], v["p_junk"]))
            if not dry_run:
                db.trends.update_one({"_id": t["_id"]}, {"$set": {"hidden": True, "hidden_reason": f"junk filter, re-checked ({v['why']})",
                                                                  "junk_recheck": {"p_junk": v["p_junk"], "by": v["by"], "at": datetime.now(timezone.utc)}}})
    if changed:
        print(f"[trends] re-checked saved stories: {'would hide' if dry_run else 'hid'} {changed}")
    return changed


def window_posts(term, recent, minute, minutes=5):
    """Every post using the term in the last few minutes (for the junk check)."""
    since = (minute - timedelta(minutes=minutes - 1)).timestamp() * 1e6
    return [p for t_us, p, ts in recent if t_us >= since and term in ts]


def first_post(term, recent, gap_min=3):
    """The post that started the current burst: walking back from now through posts using the term, the
    earliest one before a quiet gap of 3+ minutes (so an unrelated use of the word 25 minutes ago isn't picked).
    Only covers Peak's last 30 minutes in memory."""
    uses = [p for _, p, ts in recent if term in ts]
    if not uses:
        return None
    start = len(uses) - 1
    while start > 0 and uses[start]["time_us"] - uses[start - 1]["time_us"] <= gap_min * 60_000_000:
        start -= 1
    p = uses[start]
    return {"uri": p["uri"], "did": p["did"], "text": p["text"][:500], "time_us": p["time_us"], "term": term}


def posts_for(term, recent):
    """Most recent distinct posts (from the in-memory buffer) that used this term."""
    seen, out = set(), []
    for _, post, ts in reversed(recent):
        if term in ts and post["uri"] not in seen:
            seen.add(post["uri"])
            out.append(post)
            if len(out) >= config.POSTS_PER_TREND:
                break
    return out


_NB = {}


def adult_probability(text):
    """Naive Bayes (nsfw_model.json, learned from posts Bluesky labelled adult): chance a post's words are adult
    content. Catches spam that tags itself #nsfw but carries no Bluesky label."""
    if not _NB:
        import json, os, re
        m = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "nsfw_model.json")))
        _NB.update(odds=m["odds"], prior=m["prior"], tok=re.compile(m["token"]))
    z = _NB["prior"] + sum(_NB["odds"].get(w, 0.0) for w in set(_NB["tok"].findall(text.lower())))
    return 1 / (1 + np.exp(-np.clip(z, -50, 50)))


def is_nsfw(post):
    # Bluesky's own labels, or our Naive Bayes very sure (P > 0.99: 0.6% of ordinary posts, and 0-2% of the
    # posts in every real story on file, against 81-100% in the porn-spam flags)
    return bool(set(post.get("labels") or []) & config.NSFW_LABELS) or adult_probability(post.get("text", "")) > 0.99


def live_trend_ids(db):
    return {t["_id"] for t in db.trends.find({"status": {"$ne": "resolved"}}, {"_id": 1})}


_ready_indexes = set()
_no_index = set()        # models whose vector index Atlas refused to create


def ensure_index(db, emb):
    """Make sure the vector index for the current model exists (it changes if Voyage falls back). If Atlas refuses
    (the free cluster allows 3 search indexes), carry on: the story still goes up, it just can't merge by meaning."""
    if emb.provider not in _ready_indexes:
        import store
        from pymongo.errors import OperationFailure
        try:
            store.setup_vectors(db, emb)
        except OperationFailure as e:
            _no_index.add(emb.provider)
            print(f"[trends] no vector index for {emb.provider} ({str(e)[:80]}): stories still go up, merging by shared posts only")
        _ready_indexes.add(emb.provider)


def find_match(db, emb, vectors, posts):
    """Return (trend_id or None, share). Two checks:
    1. the same posts already belong to a live trend (e.g. 'taylor' and 'taylor swift' flag together);
    2. $vectorSearch: each post's nearest stored post (if similar enough) votes for its trend."""
    live = live_trend_ids(db)
    if not live:
        return None, 0.0
    uris = [p["uri"] for p in posts]
    owners = Counter(d["trend_id"] for d in db.trend_posts.find(
        {"uri": {"$in": uris}, "trend_id": {"$in": list(live)}}, {"trend_id": 1}))
    if owners:
        tid, n = owners.most_common(1)[0]
        if n / len(posts) > config.MERGE_SHARE:
            return tid, n / len(posts)
    if emb.provider in _no_index:
        return None, 0.0
    # $vectorSearch with the centre of the new posts finds which live trends are nearby
    V = np.array(vectors, dtype=float)
    V /= np.linalg.norm(V, axis=1, keepdims=True)
    hits = db.trend_posts.aggregate([
        {"$vectorSearch": {"index": f"vec_{emb.provider}", "path": emb.field, "queryVector": V.mean(0).tolist(),
                           "numCandidates": 200, "limit": 30}},
        {"$project": {"trend_id": 1}},
    ])
    nearby = Counter(h["trend_id"] for h in hits if h["trend_id"] in live)
    best, best_share = None, 0.0
    for tid, _ in nearby.most_common(2):
        # what share of the new posts sit close to that trend's centre?
        T = np.array([d[emb.field] for d in db.trend_posts.find({"trend_id": tid, emb.field: {"$exists": True}},
                                                                 {emb.field: 1})], dtype=float)
        centre = T.mean(0)
        centre /= np.linalg.norm(centre)
        share = float((((1 + V @ centre) / 2) >= config.MERGE_MIN_SCORE[emb.provider]).mean())
        if share > best_share:
            best, best_share = tid, share
    return (best if best_share > config.MERGE_SHARE else None), best_share


def wait_until_searchable(db, emb, tid, vector, timeout=20):
    """Atlas adds new posts to the vector index a few seconds after insert; wait so the
    next flag (often in the same minute) can merge with this trend."""
    import time
    if emb.provider in _no_index:
        return False
    end = time.time() + timeout
    while time.time() < end:
        hit = list(db.trend_posts.aggregate([
            {"$vectorSearch": {"index": f"vec_{emb.provider}", "path": emb.field, "queryVector": vector,
                               "numCandidates": 10, "limit": 1, "filter": {"trend_id": tid}}}]))
        if hit:
            return True
        time.sleep(1)
    return False


def varied_sample(db, emb, trend_id, k, nn=10, lam=0.7):
    """Pick the k posts the AI sees: the heart of the burst, without near-duplicates.
    Kernel density (mean cosine similarity to each post's 10 nearest neighbours: the burst is a tight cluster, the
    word's everyday chatter is scattered), then Maximal Marginal Relevance (Carbonell & Goldstein 1998) with density
    as relevance, lambda 0.7. The old picker took the most VARIED posts, which pulled in other people with the same
    name: on the real post pools of all 30 live stories it gave 4 vague titles ("various Nicks", "Andersons Across
    Media"); this one names the right story for all 4 (Nick Marsh, Josh Anderson, Roy Wood, Cole Caufield) and the
    other 26 stay right (experiments/sample_test_live.py). Done in Python on the stored vectors (a plain read sees new
    posts at once, while $vectorSearch only sees them ~10 s later, which would hold up the card)."""
    cands = [d for d in db.trend_posts.find({"trend_id": trend_id, emb.field: {"$exists": True}}).sort("time_us", -1).limit(400)
             if not is_nsfw(d)]
    if not cands:
        return []
    V = np.array([c[emb.field] for c in cands], dtype=float)
    V /= np.linalg.norm(V, axis=1, keepdims=True)
    if len(cands) <= 2:
        return cands
    S = V @ V.T
    np.fill_diagonal(S, -1.0)
    dens = np.sort(S, axis=1)[:, -min(nn, len(cands) - 1):].mean(axis=1)
    picked = [int(dens.argmax())]   # start at the densest post: the heart of the burst
    while len(picked) < min(k, len(cands)):
        score = lam * dens - (1 - lam) * S[:, picked].max(axis=1)
        score[picked] = -np.inf
        picked.append(int(score.argmax()))
    return [cands[i] for i in picked]


WEBSITE_LEVEL = 0.01   # the website shows only the "sure" stories


def wanted_level():
    """The loosest sensitivity anyone has chosen: flags looser than that would only cost AI calls."""
    from db import get_db
    levels = [s.get("sensitivity", WEBSITE_LEVEL) for s in get_db().telegram_subscribers.find({}, {"sensitivity": 1})]
    return max([WEBSITE_LEVEL] + levels)


def handle_flag(db, emb, explainer, flag, recent, minute, on_placed=None):
    term = flag["term"]
    if flag.get("level", 0) > wanted_level():
        print(f"[trends] '{term}' passed only at the {flag['level']:.0%} level, which nobody has chosen: skipped")
        return None
    # junk check first, with no AI: bots, copy-paste runs and scheduled posts never reach the explainer
    main = _main_db()
    wp = window_posts(term, recent, minute)
    feats = junk.features(wp, junk.clock_hours(db, term, minute), junk.bot_share(main, wp))
    verdict = judge(db).verdict(feats)
    if not db.name.endswith("_replay") and (verdict["p_junk"] > 0.9 or verdict["p_junk"] < 0.5):
        # sure either way: teach the accounts' reputations (replays don't, or a replayed day would count twice)
        junk.learn_accounts(main, [p["did"] for p in wp], verdict["p_junk"] > 0.9)
    db.junk_scores.insert_one({"term": term, "minute": minute, "features": feats, "verdict": verdict, "flag": flag})
    if verdict["junk"]:
        print(f"[trends] '{term}' is JUNK ({verdict['why']}; {verdict['by']}), not explained")
        return None
    posts = posts_for(term, recent)
    if len(posts) < 5:
        print(f"[trends] '{term}': only {len(posts)} posts in memory, skipping")
        return None
    nsfw_share = sum(map(is_nsfw, posts)) / len(posts)
    vectors = emb.embed([p["text"] for p in posts])
    ensure_index(db, emb)
    match, share = find_match(db, emb, vectors, posts)

    first = first_post(term, recent)
    if match:
        db.trends.update_one({"_id": match}, {"$addToSet": {"terms": term, "accounts": {"$each": sorted({p["did"] for p in wp})[:100]}},
                                              "$set": {"last_flag": minute},
                                              "$min": {"level": flag.get("level", 1.0)},
                                              "$push": {"term_log": {"term": term, "minute": minute}}})
        if first:   # keep whichever of its words started earliest
            db.trends.update_one({"_id": match, "$or": [{"first_post": None}, {"first_post.time_us": {"$gt": first["time_us"]}}]},
                                 {"$set": {"first_post": first}})
        if verdict.get("campaign"):
            db.trends.update_one({"_id": match}, {"$set": {"campaign": True}})
        tid = match
        print(f"[trends] '{term}' MERGED into existing trend ({share:.0%} of its posts matched)")
    else:
        tid = db.trends.insert_one({
            "terms": [term], "first_term": term, "created_at": minute, "last_flag": minute,
            "status": "live", "flag": flag, "term_log": [{"term": term, "minute": minute}],
            "level": flag.get("level", 1.0), "first_post": first, "campaign": bool(verdict.get("campaign")),
            "junk_check": {"features": feats, "p_junk": verdict["p_junk"], "by": verdict["by"]},
            "accounts": sorted({p["did"] for p in wp})[:300]}).inserted_id
        print(f"[trends] '{term}' is a NEW trend (best overlap {share:.0%})")
    if on_placed:
        on_placed()   # the forecaster may now forecast this minute: the trend's words are settled

    have = {d["uri"] for d in db.trend_posts.find({"trend_id": tid}, {"uri": 1})}
    docs = [{"trend_id": tid, "term": term, "uri": p["uri"], "did": p["did"], "text": p["text"],
             "time_us": p["time_us"], "labels": p.get("labels", []), "model": emb.provider, emb.field: v}
            for p, v in zip(posts, vectors) if p["uri"] not in have]
    if docs:
        db.trend_posts.insert_many(docs)

    explain_trend(db, emb, explainer, tid, nsfw_share, posts)
    if docs:
        # card is up; now wait until Atlas can search these posts, so the next flag
        # (often in the same minute) can merge with this trend
        wait_until_searchable(db, emb, tid, docs[0][emb.field])
    return tid


def explain_trend(db, emb, explainer, tid, nsfw_share, posts=()):
    trend = db.trends.find_one({"_id": tid})
    if nsfw_share > 0.3:
        # adult content (Bluesky's labels or our Naive Bayes): hidden straight away, no AI call spent on it
        db.trends.update_one({"_id": tid}, {"$set": {"hidden": True, "hidden_reason": "adult content",
                                                     "nsfw_share": nsfw_share, "explained_at": datetime.now(timezone.utc)}})
        print(f"[trends] {trend['terms']} hidden: adult content ({nsfw_share:.0%} of posts), no AI call")
        return
    sample = varied_sample(db, emb, tid, config.SAMPLE_POSTS)
    info = explainer.explain(trend["terms"], sample or list(posts)[:config.SAMPLE_POSTS])
    hidden_reason = None if info["safe_for_demo"] else (info.get("error") or "LLM marked unsafe")
    db.trends.update_one({"_id": tid}, {"$set": {
        **{k: info[k] for k in ("title", "one_line", "category", "safe_for_demo")},
        "hidden": hidden_reason is not None, "hidden_reason": hidden_reason, "nsfw_share": nsfw_share,
        "explained_at": datetime.now(timezone.utc),
        "sample": [s["text"][:200] for s in sample[:5]]}})
    print(f"[trends] {trend['terms']} -> {info.get('title')!r}: {info.get('one_line')!r}"
          + (f"  [HIDDEN: {hidden_reason}]" if hidden_reason else ""))


def retry_unexplained(db, emb, explainer):
    """Trends hidden only because no AI model answered get another go (open trends only)."""
    for t in db.trends.find({"hidden_reason": "AI unavailable", "status": {"$ne": "resolved"}}, {"_id": 1, "nsfw_share": 1}):
        explain_trend(db, emb, explainer, t["_id"], t.get("nsfw_share", 0))
