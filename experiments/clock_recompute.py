"""Recompute the 'posts on a schedule' clue for every labelled flag, properly: in each of the 6 earlier hours, did
the word SPIKE at this minute (+-1) compared with the 20 minutes around it (Poisson test, p < 0.01, at least 3
posts)? The old clue only asked for 3+ posts, which any common word ("pick", "block") has every minute.
Writes the new value into junk_labels.json as features.clock (old value kept as clock_old)."""
import json, os, sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tokens, junk
d = json.load(open("junk_labels.json")); rows = d["rows"]
terms = {r["term"] for r in rows}
counts = defaultdict(lambda: defaultdict(set))       # term -> minute -> authors
seen = set()
for f in ("raw_20261214", "raw_20261215", "backfill_20261215_0510_1526", "raw_20261218"):
    for line in open(f"data/{f}.jsonl"):
        try: p = json.loads(line)
        except Exception: continue
        if p.get("lang_ok") is False or p.get("uri") in seen: continue
        seen.add(p.get("uri"))
        ts = set(tokens.terms(p["text"])) & terms
        if not ts: continue
        m = int(p["time_us"] // 60_000_000)
        for t in ts: counts[t][m].add(p["did"])
    print("read", f, flush=True)
changed = 0
for r in rows:
    m = int(datetime.fromisoformat(r["minute"]).timestamp() // 60)
    c = {k: len(v) for k, v in counts[r["term"]].items()}
    new = junk.clock_from_counts(lambda k: c.get(k, 0), m)
    r["features"].setdefault("clock_old", r["features"]["clock"])
    if new != r["features"]["clock"]: changed += 1
    r["features"]["clock"] = new
json.dump(d, open("junk_labels.json", "w"), indent=0)
print(f"{changed} of {len(rows)} flags changed;", "real flags with clock>=3 now:", sum(1 for r in rows if r["y_junk"] == 0 and r["features"]["clock"] >= 3),
      "| junk flags with clock>=3 now:", sum(1 for r in rows if r["y_junk"] == 1 and r["features"]["clock"] >= 3),
      "(before:", sum(1 for r in rows if r["y_junk"] == 1 and r["features"]["clock_old"] >= 3), ")")
