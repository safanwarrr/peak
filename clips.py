"""Saves a replay clip (a short jsonl file) around every live trend, so the demo can be
replayed offline with real trends in it. Run by the worker; can also be run by hand."""
import glob
import json
import os
import re
from datetime import datetime, timedelta, timezone
import config

CLIP_DIR = os.path.join(config.DATA_DIR, "clips")


def _utc(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _cut(start, end, path):
    """Copy every saved post with start <= time < end into `path`. Returns how many."""
    lo, hi = start.timestamp() * 1e6, end.timestamp() * 1e6
    days = {(start + timedelta(days=i)).strftime("%Y%m%d") for i in range((end - start).days + 2)}
    files = sorted(f for f in glob.glob(os.path.join(config.DATA_DIR, "raw_*.jsonl"))
                   if f[-14:-6] in days)
    n, tmp = 0, path + ".part"
    with open(tmp, "w") as out:
        for f in files:
            with open(f) as fh:
                for line in fh:
                    t = json.loads(line)["time_us"]
                    if lo <= t < hi:
                        out.write(line)
                        n += 1
    os.replace(tmp, path)  # only appears once complete
    return n


def save_pending(db, now=None):
    """Save clips for trends whose 'after' window has finished. Safe to call repeatedly."""
    os.makedirs(CLIP_DIR, exist_ok=True)
    now = now or datetime.now(timezone.utc)
    saved = []
    for s in db.spikes.find({"clip": {"$exists": False}}).sort("minute", 1):
        m = _utc(s["minute"])
        if m + timedelta(minutes=config.CLIP_AFTER_MIN) > now:
            continue  # trend still unfolding; wait
        # if an existing clip already covers this trend well, reuse it instead of saving a copy
        cover = db.clips.find_one({"start": {"$lte": m - timedelta(minutes=20)},
                                   "end": {"$gte": m + timedelta(minutes=30)}})
        if cover:
            db.spikes.update_one({"_id": s["_id"]}, {"$set": {"clip": cover["file"]}})
            db.clips.update_one({"_id": cover["_id"]}, {"$addToSet": {"terms": s["term"]}})
            continue
        start = m - timedelta(minutes=config.CLIP_BEFORE_MIN)
        end = m + timedelta(minutes=config.CLIP_AFTER_MIN)
        slug = re.sub(r"[^a-z0-9]+", "-", s["term"].lower()).strip("-")[:30]
        path = os.path.join(CLIP_DIR, f"clip_{m:%Y%m%d_%H%M}_{slug}.jsonl")
        n = _cut(start, end, path)
        db.clips.insert_one({"file": path, "start": start, "end": end, "posts": n, "terms": [s["term"]]})
        db.spikes.update_one({"_id": s["_id"]}, {"$set": {"clip": path}})
        saved.append((path, n))
        print(f"[clips] saved {path} ({n} posts)")
    return saved


if __name__ == "__main__":
    from db import get_db
    print(save_pending(get_db()) or "no finished trends waiting for a clip")
