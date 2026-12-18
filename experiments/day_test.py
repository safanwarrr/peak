"""Offline test on a recorded day: Peak's real counter, detector and junk judge, no database, no AI.
  python experiments/day_test.py data/raw_20261218.jsonl"""
import json, os, sys, time, re
from collections import Counter, defaultdict, deque
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config, junk
from counter import MinuteCounter
from detector import SpikeDetector
from trends import window_posts, first_post, is_nsfw

path = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else "experiments/results/day_test.json"
c, d, judge = MinuteCounter(), SpikeDetector(), junk.Judge(None)
hist = defaultdict(dict)              # term -> {minute_index: count}
flags, t0, mi, n_bad, n_parse = [], time.time(), 0, 0, 0
minute_rows = []
for line in open(path):
    try: post = json.loads(line)
    except Exception: n_bad += 1; continue
    if post.get("lang_ok") is False: continue
    closed = c.add(post)
    if not closed: continue
    minute, counts, n = closed
    t1 = time.perf_counter(); fl, top = d.update(counts); dt = time.perf_counter() - t1
    minute_rows.append({"m": minute.isoformat(), "n": n, "terms": len(counts), "secs": round(dt, 3), "warm": d.warming_up})
    for t, x in counts.items():
        if x >= 3: hist[t][mi] = x
    for f in fl:
        term = f["term"]
        clock = sum(1 for h in range(1, 7) if any(hist[term].get(mi - 60 * h + k, 0) >= 3 for k in (-1, 0, 1)))
        posts = window_posts(term, c.recent, minute)
        feats = junk.features(posts, clock)
        v = judge.verdict(feats)
        fp = first_post(term, c.recent)

        flags.append({"i": mi, "minute": minute.isoformat(), "term": term, "level": f["level"], "count": f["count"],
                      "baseline": f["baseline"], "feats": feats, "verdict": v, "nsfw": round(sum(map(is_nsfw, posts)) / max(1, len(posts)), 2),
                      "first_post": fp and fp["time_us"], "n_posts": len(posts),
                      "sample": [p["text"][:160] for p in posts[:6]]})
    mi += 1
# lead: busiest minute (3-min average) within 3 h after the flag
for f in flags:
    h = hist[f["term"]]; i = f["i"]
    xs = [sum(h.get(j + k, 0) for k in (-1, 0, 1)) / 3 for j in range(i, i + 180)]
    best = max(range(len(xs)), key=lambda k: xs[k])
    f["lead_min"] = best; f["peak_avg"] = round(xs[best], 1)
json.dump({"file": path, "minutes": minute_rows, "flags": flags, "bad_lines": n_bad, "judge": judge.how,
           "secs": round(time.time() - t0)}, open(out, "w"), indent=1)
lv = Counter(f["level"] for f in flags); jk = sum(f["verdict"]["junk"] for f in flags)
print(f"{len(minute_rows)} minutes, {len(flags)} flags {dict(lv)}, junk {jk}, bad lines {n_bad}, {time.time()-t0:.0f}s, judge {judge.how}")
