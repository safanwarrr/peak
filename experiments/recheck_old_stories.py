"""One-off: stories saved before Peak kept their junk clues are judged again from the recordings (the clues of the
flag that made them, in experiments/results/flags_all.json). APPLY=1 hides the ones now judged junk (not deleted)."""
import json, os, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import junk
from db import get_db
db = get_db(); j = junk.Judge(db)
flags = [f for n in ("raw_20261215", "raw_20261218", "backfill_20261215_0510_1526") for f in json.load(open(f"experiments/results/flags_{n}.json"))]
for t in db.trends.find({"hidden": False, "junk_check": {"$exists": False}}, {"terms": 1, "title": 1, "created_at": 1}):
    near = [f for f in flags if f["term"] in t["terms"] and abs(datetime.fromisoformat(f["minute"]) - t["created_at"]) < timedelta(minutes=45)]
    if not near:
        print(t.get("title"), "- not in the recordings, left alone"); continue
    vs = [j.verdict(junk.features(f["posts"], f["clock"])) for f in near]
    v = max(vs, key=lambda v: v["p_junk"]) if all(v["junk"] for v in vs) else min(vs, key=lambda v: v["p_junk"])
    print(t.get("title"), [f["term"] for f in near], "JUNK" if v["junk"] else "keep", v["p_junk"])
    if v["junk"] and os.environ.get("APPLY"):
        db.trends.update_one({"_id": t["_id"]}, {"$set": {"hidden": True, "hidden_reason": f"junk filter, re-checked ({v['why']})",
                                                          "junk_recheck": {"p_junk": v["p_junk"], "by": v["by"], "at": datetime.now(timezone.utc)}}})
        print("   hidden")
