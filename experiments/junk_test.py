"""Can junk (bots, copy-paste runs, scheduled posts) be told apart from real stories without any AI?
Takes the words the surprise rule flagged in the recorded hours and checks three things for each:
  - copy-paste: share of its posts that are near-copies of another post (same words, numbers ignored)
  - few voices: share of its posts written by its 3 busiest accounts
  - on the clock: the same word also burst at the same minute past the hour in earlier hours

  python experiments/junk_test.py"""
import json
import os
import re
import statistics
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import spotting_test as st
import surprise_test as sp
import tokens
from counter import minute_of

WINDOW = 5   # minutes of posts looked at, ending at the flag


def words(text):
    return frozenset(re.sub(r"[0-9]+", "#", text.lower()).split())


def near_copy_share(texts):
    sets = [words(t) for t in texts]
    dup = 0
    for i, a in enumerate(sets):
        for j, b in enumerate(sets):
            if i != j and a and b and len(a & b) / len(a | b) >= 0.6:
                dup += 1
                break
    return dup / max(1, len(sets))


def on_the_clock(minutes, i, term):
    """Hours before this one where the word also had >= 3 posts within a minute of the same time past the hour."""
    hits = 0
    for h in range(1, 13):
        j = i - 60 * h
        if j < 0:
            break
        if max(minutes[k][2].get(term, 0) for k in range(max(0, j - 1), j + 2)) >= 3:
            hits += 1
    return hits


def is_junk(copy, voices, clock):
    return copy >= 0.5 or voices >= 0.6 or clock >= 2


if __name__ == "__main__":
    minutes = st.count_minutes()
    vols = [n for _, n, _ in minutes]
    med = statistics.median(vols)
    st.BAD.update(i for i, n in enumerate(vols) if n > 2.5 * med or n < 0.3 * med)
    st.BAD.update(i + k for i in list(st.BAD) for k in range(1, 4))
    flags = sp.detect(minutes, 0.1, 2)
    print(f"{len(flags)} words flagged by the surprise rule; reading their posts…", flush=True)

    want = defaultdict(set)   # minute -> flagged terms whose window covers it
    for i, t in flags:
        for k in range(i - WINDOW + 1, i + 1):
            want[minutes[k][0]].add(t)
    posts = defaultdict(list)  # (flag minute index, term) -> [(did, text)]
    index = {(t, minutes[k][0]): i for i, t in flags for k in range(i - WINDOW + 1, i + 1)}
    for f in st.FILES:
        for line in open(f):
            p = json.loads(line)
            m = minute_of(p["time_us"])
            if m not in want:
                continue
            ts = set(tokens.terms(p["text"]))
            for t in want[m] & ts:
                posts[(index[(t, m)], t)].append((p["did"], p["text"]))

    junk = 0
    for i, t in flags:
        ps = posts[(i, t)]
        copy = near_copy_share([x for _, x in ps])
        top3 = sum(c for _, c in Counter(d for d, _ in ps).most_common(3)) / max(1, len(ps))
        clock = on_the_clock(minutes, i, t)
        j = is_junk(copy, top3, clock)
        junk += j
        ex = (ps[0][1].replace("\n", " ")[:70] if ps else "")
        print(f"{'JUNK' if j else 'keep':4}  {minutes[i][0]:%d %H:%M}  {t:24.24} copy {copy:4.0%}  top-3 accounts {top3:4.0%}  "
              f"same time earlier: {clock}h  | {ex}")
    print(f"\n{junk} of {len(flags)} flags removed as junk")
