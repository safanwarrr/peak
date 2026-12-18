"""Does Peak spot stories before they peak? Replays recorded posts offline (no database, no AI, live Peak untouched)
and compares today's fixed spotting rules with adaptive ones.

  python experiments/spotting_test.py            # counts the posts once (a few minutes), then compares the rules

For every word a rule flags, it finds that word's busiest minute (3-minute average) in the 3 hours after,
and reports the lead: minutes between being spotted and the busiest minute."""
import json
import math
import os
import pickle
import statistics
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
from counter import MinuteCounter

FILES = ["data/backfill_20261214_1630_0509.jsonl", "data/backfill_20261215_0510_1526.jsonl"]
CACHE = "data/spotting_counts.pkl"
BAD = set()
KEEP = 2   # per-minute counts below this are dropped from the cache (they barely move a baseline)


def count_minutes():
    if os.path.exists(CACHE):
        return pickle.load(open(CACHE, "rb"))
    c, minutes = MinuteCounter(), []
    for f in FILES:
        for i, line in enumerate(open(f)):
            closed = c.add(json.loads(line))
            if closed:
                m, counts, n = closed
                minutes.append((m, n, {t: x for t, x in counts.items() if x >= KEEP}))
            if i % 200_000 == 0:
                print(f"  {f[-30:]}: {i:,} posts", flush=True)
    pickle.dump(minutes, open(CACHE, "wb"))
    return minutes


def detect(minutes, rule):
    """Run one rule over the minutes. Returns [(minute_index, term)]."""
    a = config.EWMA_ALPHA
    lam, var, streak, flagged, out = {}, {}, {}, set(), []
    vol = None
    for i, (_, n, counts) in enumerate(minutes):
        if i in BAD:
            continue
        vol = n if vol is None else 0.97 * vol + 0.03 * n          # how busy Bluesky is (about a 30-min average)
        corr = 1 - (1 - a) ** max(i, 1)
        for term in set(lam) | set(counts):
            x = counts.get(term, 0)
            base = lam.get(term, 0.0) / corr if i else x
            if rule["noise"]:   # this word's own usual jumpiness, not a fixed formula
                spread = max(var.get(term, 0.0) / corr, base) if i else base
            else:
                spread = base
            z = (x - base) / math.sqrt(spread + 1)
            need = rule["min"] * (vol / rule["vol_ref"]) if rule["vol_ref"] else rule["min"]
            need = max(rule.get("floor", 0), need)
            if i >= config.WARMUP_MINUTES and x >= need and z >= rule["z"]:
                streak[term] = streak.get(term, 0) + 1
                fast = rule.get("fast_z") and z >= rule["fast_z"]
                if (streak[term] >= rule["streak"] or fast) and term not in flagged:
                    flagged.add(term)
                    out.append((i, term))
            else:
                streak.pop(term, None)
            new = (1 - a) * lam.get(term, 0.0) + a * x
            if new < config.BASELINE_PRUNE and x == 0:
                lam.pop(term, None); var.pop(term, None)
            else:
                lam[term] = new
                var[term] = (1 - a) * var.get(term, 0.0) + a * (x - base) ** 2
    return out


def lead(minutes, i, term):
    """Minutes from the flag to the word's busiest 3-minute stretch in the next 3 hours (looking back 10 min too)."""
    lo, hi = max(0, i - 10), min(len(minutes), i + 180)
    xs = [0 if j in BAD else minutes[j][2].get(term, 0) for j in range(lo, hi)]
    sm = [sum(xs[max(0, k - 1):k + 2]) / 3 for k in range(len(xs))]
    k = max(range(len(sm)), key=lambda k: sm[k])
    return (lo + k) - i, round(sm[k])


RULES = {
    "Today (fixed: 15 posts, 6x, 2 min)": dict(min=15, z=6, streak=2, noise=False, vol_ref=None),
    "Adaptive": dict(min=15, z=6, streak=2, noise=True, vol_ref=None, fast_z=12, floor=6, vol_ref_auto=True),
    "Just looser (8 posts, 4x, 1 min)": dict(min=8, z=4, streak=1, noise=False, vol_ref=None),
}

if __name__ == "__main__":
    print("Counting words per minute…", flush=True)
    minutes = count_minutes()
    vols = [n for _, n, _ in minutes]
    med = statistics.median(vols)
    # a gap in the recording, or the catch-up burst right after one, isn't real Bluesky activity
    BAD.update(i for i, n in enumerate(vols) if n > 2.5 * med or n < 0.3 * med)
    BAD.update(i + k for i in list(BAD) for k in range(1, 4))
    print(f"ignoring {len(BAD)} minutes around gaps in the recording")
    print(f"{len(minutes)} minutes ({minutes[0][0]:%d %b %H:%M} → {minutes[-1][0]:%d %b %H:%M}), "
          f"median {statistics.median(vols):.0f} posts/min\n")
    for name, rule in RULES.items():
        if rule.pop("vol_ref_auto", False):
            rule["vol_ref"] = statistics.median(vols)
        flags = detect(minutes, rule)
        rows = [(minutes[i][0], t, *lead(minutes, i, t)) for i, t in flags]
        early = [r for r in rows if r[2] >= 5]
        print(f"== {name}: {len(rows)} flags, {len(early)} spotted 5+ min before their busiest minute"
              + (f", median lead {statistics.median(r[2] for r in rows):.0f} min" if rows else ""))
        for m, t, ld, pk in rows:
            print(f"   {m:%d %b %H:%M}  {t:28.28}  lead {ld:+4d} min  (busiest ~{pk}/min)")
        print()
