"""Replay a recorded day through counter + spike detector + word groups; print the groups flagged.
  python experiments/groups_test.py data/raw_20261218.jsonl"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from counter import MinuteCounter
from detector import SpikeDetector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import groups, junk, trends
J = junk.Judge(None)
path = sys.argv[1]
mc, det = MinuteCounter(), SpikeDetector()
kept = []; seen = {}; t0 = time.time(); n_flags = 0
for line in open(path):
    p = json.loads(line)
    if p.get("lang_ok") is False: continue
    cl = mc.add(p)
    if not cl: continue
    m, counts, n = cl
    flags, _ = det.update(counts)
    if det.warming_up or det.minutes % 2: continue          # every 2 minutes is enough for the test
    for f in groups.find_groups(mc.recent, det.usual, det.flagged, p["time_us"], len(det.lam)):
        key = frozenset(f["terms"])
        if any(len(key & k) >= max(1, len(key) // 2) for k in seen): continue
        seen[key] = m; n_flags += 1
        since = p["time_us"] - 5 * 60_000_000
        posts = [{"did": q["did"], "text": q["text"], "link": q.get("link")} for t, q, ts in mc.recent if t >= since and set(ts) & set(f["terms"])]
        v = J.verdict(junk.features(posts, 0))
        adult = sum(map(trends.is_nsfw, posts)) / max(1, len(posts)) > 0.3
        tag = "JUNK " if v["junk"] else "ADULT" if adult else "SHOWN"
        kept.append(tag == "SHOWN")
        print(f"{tag} {m:%H:%M} GROUP {f['terms'][:8]} {f['count']} accts vs {f['baseline']} usual, p={f['p']:.1e}")
print(f"{sum(kept)} of {n_flags} groups shown after the junk and adult checks, {time.time()-t0:.0f}s")
