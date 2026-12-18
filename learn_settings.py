"""Learns Peak's spotting settings from recorded posts, instead of us picking them. Re-run it whenever there's
more recorded data:  python learn_settings.py  -> writes learned_settings.json and junk_seed.json

  learning speed   the one that best predicts each word's next minute (highest average log-likelihood)
  new-word level   } the pair giving the most real stories minus junk flags (junk judged by junk.py),
  minutes in a row }   so each junk alert costs as much as a real story is worth
The only choice left to people is the sensitivity (false-alarm level), which each journalist picks."""
import json
import os
import statistics
import sys
from collections import defaultdict

import numpy as np
from scipy.special import gammaln

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "experiments"))
import spotting_test as st
import tokens
from counter import minute_of
from detector import LEVELS, SETTINGS_FILE, SpikeDetector
import junk

WINDOW = 5


def good_minutes(minutes):
    vols = [n for _, n, _ in minutes]
    med = statistics.median(vols)
    bad = {i for i, n in enumerate(vols) if n > 2.5 * med or n < 0.3 * med}
    bad |= {i + k for i in list(bad) for k in range(1, 4)}
    return [m for i, m in enumerate(minutes) if i not in bad]


def learn_alpha(minutes):
    totals = defaultdict(int)
    for _, _, c in minutes:
        for t, x in c.items():
            totals[t] += x
    words = [t for t, n in totals.items() if n >= 30]
    col = {t: j for j, t in enumerate(words)}
    X = np.zeros((len(minutes), len(words)))
    for i, (_, _, c) in enumerate(minutes):
        for t, x in c.items():
            if t in col:
                X[i, col[t]] = x
    best = None
    for half_life in (5, 10, 20, 30, 45, 60, 90, 120, 240):
        a = 1 - 0.5 ** (1 / half_life)
        lam, ll, n = X[0].copy(), 0.0, 0
        for i in range(1, len(X)):
            corr = 1 - (1 - a) ** i
            mu = np.maximum(lam / corr, 0.05)
            if i > 15:
                x = X[i]
                ll += float((x * np.log(mu) - mu - gammaln(x + 1)).sum()); n += x.size
            lam = (1 - a) * lam + a * X[i]
        score = ll / n
        print(f"  half-life {half_life:>3} min: average log-likelihood {score:.4f}")
        if best is None or score > best[0]:
            best = (score, a, half_life)
    return best


def run(minutes, settings):
    det = SpikeDetector(settings)
    flags = []
    for i, (m, _, counts) in enumerate(minutes):
        for f in det.update(counts)[0]:
            flags.append((i, f))
    return flags, det


def clock_from_cache(minutes, i, term):
    hits = 0
    for h in range(1, 7):
        j = i - 60 * h
        if j < 1:
            break
        if max(minutes[k][2].get(term, 0) for k in (j - 1, j, j + 1)) >= 3:
            hits += 1
    return hits


def features_for(minutes, flag_sets):
    """Junk features for every (minute index, term) in any of the runs, reading the recorded posts once."""
    want = defaultdict(set)    # minute -> terms needed
    for flags in flag_sets:
        for i, f in flags:
            for k in range(max(0, i - WINDOW + 1), i + 1):
                want[minutes[k][0]].add(f["term"])
    by_minute = defaultdict(list)   # (term, minute) -> posts
    for path in st.FILES:
        for line in open(path):
            p = json.loads(line)
            m = minute_of(p["time_us"])
            if m in want:
                for t in want[m] & set(tokens.terms(p["text"])):
                    by_minute[(t, m)].append(p)
    out = {}
    for flags in flag_sets:
        for i, f in flags:
            key = (i, f["term"])
            if key not in out:
                ps = [p for k in range(max(0, i - WINDOW + 1), i + 1) for p in by_minute.get((f["term"], minutes[k][0]), [])]
                out[key] = junk.features(ps, clock_from_cache(minutes, i, f["term"]))
    return out


if __name__ == "__main__":
    minutes = good_minutes(st.count_minutes())
    print(f"{len(minutes)} recorded minutes\n\nLearning speed:")
    _, alpha, half_life = learn_alpha(minutes)
    print(f"  -> half-life {half_life} min (alpha {alpha:.4f})")

    print("\nNew-word level and minutes in a row (judged at the balanced 10% level):")
    runs = {}
    for rate in (0.05, 0.1, 0.2, 0.5, 1.0):
        for k in (1, 2, 3):
            flags = run(minutes, {"alpha": alpha, "new_word_rate": rate, "streak": k})[0]
            if len(flags) > 3000:
                print(f"  new-word {rate}, {k} min: {len(flags)} flags, far too many, skipped")
                continue
            runs[(rate, k)] = flags
    feats = features_for(minutes, runs.values())
    judge = junk.Judge()   # tested cut-offs: no seed yet
    best = None
    for (rate, k), flags in runs.items():
        bal = [(i, f) for i, f in flags if f["level"] <= 0.10]
        verdicts = [judge.verdict(feats.get((i, f["term"]), {"copy": 0, "voices": 0, "clock": 0})) for i, f in bal]
        real = sum(not v["junk"] for v in verdicts)
        net = real - (len(bal) - real)
        print(f"  new-word {rate}, {k} min: {len(bal)} flags, {real} real, {len(bal) - real} junk -> net {net}")
        if best is None or net > best[0]:
            best = (net, rate, k)
    # Honest note (18 Dec): "real minus junk" picks a setting that flags only ~4 stories a day, because the junk
    # filter already removes junk before anyone sees it, so junk costs little. Until journalists' feedback can
    # score settings properly, we use the pair checked by hand on the recorded hours: new-word 0.2, 2 minutes
    # (59 flags: the filter removed 41, all genuine junk; about 14 of the 18 kept were real stories).
    print(f"  best by real-minus-junk: new-word {best[1]}, {best[2]} min (too few stories to be useful)")
    new_rate, streak = 0.2, 2
    print(f"  -> using the hand-checked pair: new-word level {new_rate}, {streak} min in a row")

    json.dump({"alpha": round(alpha, 5), "half_life_min": half_life, "new_word_rate": round(new_rate, 4),
               "streak": streak, "learned_from_minutes": len(minutes),
               "note": "alpha learned from data; new_word_rate and streak hand-checked until feedback can score them", "levels": list(LEVELS)},
              open(SETTINGS_FILE, "w"), indent=1)
    seed = [feats[(i, f["term"])] for i, f in runs[(new_rate, streak)] if (i, f["term"]) in feats]
    json.dump(seed, open(junk.SEED_FILE, "w"))
    print(f"\nSaved {os.path.basename(SETTINGS_FILE)} and {len(seed)} scored flags to {os.path.basename(junk.SEED_FILE)}")
