"""Recall check: words that clearly burst today (peak 5-minute rate >= 6x their own day median and >= 6/min)
but that Peak did not flag. Prints them with sample posts so a person can judge whether a real story was missed."""
import json, sys, os, statistics
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from counter import MinuteCounter
path = sys.argv[1]
c = MinuteCounter(); series = defaultdict(dict); samples = defaultdict(list); mi = 0
for line in open(path):
    p = json.loads(line)
    if p.get("lang_ok") is False: continue
    closed = c.add(p)
    if closed:
        _, counts, _ = closed
        for t, x in counts.items():
            if x >= 2: series[t][mi] = x
        mi += 1
flagged = {f["term"] for f in json.load(open("experiments/results/day_test.json"))["flags"]}
rows = []
for t, s in series.items():
    if sum(s.values()) < 60: continue
    xs = [s.get(i, 0) for i in range(mi)]
    roll = [sum(xs[i:i+5]) / 5 for i in range(mi - 4)]
    pk = max(range(len(roll)), key=lambda i: roll[i])
    med = statistics.median(xs)
    if roll[pk] >= 6 and roll[pk] >= 6 * max(med, 0.5):
        rows.append((roll[pk] / max(med, 0.5), t, pk, roll[pk], med))
rows.sort(reverse=True)
json.dump([{"term": t, "peak_i": pk, "peak": r, "median": m, "flagged": t in flagged} for _, t, pk, r, m in rows],
          open("experiments/results/missed_test.json", "w"), indent=1)
for ratio, t, pk, r, m in rows[:60]:
    print(f"{t[:28]:28} x{ratio:5.1f} peak {r:5.1f}/min at minute {pk} median {m} {'FLAGGED' if t in flagged else ''}")
