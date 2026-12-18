"""Dump every flag Peak's detector raises in a recording, with the posts behind it (for labelling and for
testing junk-filter features). No database, no AI.
  python experiments/flag_dump.py FILE OUT.json"""
import json, os, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from counter import MinuteCounter
from detector import SpikeDetector
from trends import window_posts
path, out = sys.argv[1], sys.argv[2]
c, d = MinuteCounter(), SpikeDetector()
hist = defaultdict(dict); mi = 0; flags = []
for line in open(path):
    try: post = json.loads(line)
    except Exception: continue
    if post.get("lang_ok") is False: continue
    closed = c.add(post)
    if not closed: continue
    minute, counts, n = closed
    fl, _ = d.update(counts)
    for t, x in counts.items():
        if x >= 3: hist[t][mi] = x
    for f in fl:
        term = f["term"]
        clock = sum(1 for h in range(1, 7) if any(hist[term].get(mi - 60 * h + k, 0) >= 3 for k in (-1, 0, 1)))
        posts = window_posts(term, c.recent, minute)
        flags.append({"file": os.path.basename(path), "minute": minute.isoformat(), "term": term, "level": f["level"],
                      "clock": clock, "posts": [{"did": p["did"], "text": p["text"][:600], "link": p.get("link", ""),
                                                 "labels": p.get("labels", [])} for p in posts]})
    mi += 1
json.dump(flags, open(out, "w"))
print(path, len(flags), "flags")
