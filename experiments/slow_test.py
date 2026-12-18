"""Test the slow-story detector on recorded days: which words does it flag, at which K / H?
  python experiments/slow_test.py"""
import json, os, sys, pickle
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from counter import MinuteCounter
import slow
CACHE = "data/slow_minutes_{}.pkl"
def minutes(path, tag):
    c = CACHE.format(tag)
    if os.path.exists(c): return pickle.load(open(c, "rb"))
    mc, out = MinuteCounter(), []
    for line in open(path):
        p = json.loads(line)
        if p.get("lang_ok") is False: continue
        cl = mc.add(p)
        if cl:
            m, counts, n = cl; out.append((m, {t: x for t, x in counts.items() if x >= 1}, n))
    pickle.dump(out, open(c, "wb")); return out
days = {"15": minutes("data/raw_20261215.jsonl", "15"), "18": minutes("data/raw_20261218.jsonl", "18")}
# hour-of-day profile learned from a different day (15 Dec backfill, 05:10-15:26), as Peak would have after running
PROF = "data/slow_profile_test.json"
if os.path.exists(PROF): os.remove(PROF)
bf = minutes("data/backfill_20261215_0510_1526.jsonl", "bf15")
learner = slow.SlowDetector(profile_file=PROF)
for m, counts, n in bf: learner.update(counts, n, m)
learner._learn_hour(None)
print("profile hours:", sorted(k for k in learner.profile if not k.startswith("w")))
grid = [(k, h) for k in (2.0, 3.0) for h in (5.0, 10.0, 20.0, 40.0)] if len(sys.argv) < 2 else [tuple(map(float, sys.argv[1:3]))]
for k, h in grid:
    res = {}
    for d, mins in days.items():
        det = slow.SlowDetector(k=k, h=h, profile_file=None); fl = []
        if os.environ.get("SEASONAL"): det.profile = json.load(open(PROF))
        for m, counts, n in mins:
            for f in det.update(counts, n, m):
                fl.append(f"{m:%H:%M} {f['term']}({f['p_change']:.2f})")
        res[d] = fl
    print(f"K={k} H={h}: 15 Dec {len(res['15'])} flags, 18 Dec {len(res['18'])} flags")
    for d in res: print(f"   {d}: {', '.join(res[d][:30])}")
