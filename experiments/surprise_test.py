"""The surprise-score rule, tested offline on the recorded hours (live Peak untouched).

Each minute, every word gets a surprise score: the chance of seeing at least this many posts if it were a normal
minute for that word, using the word's own usual level AND its own usual ups and downs (negative binomial).
Then, across all words that minute, only the most surprising are flagged, as many as keeps the expected share
of false alarms at Q (Benjamini-Hochberg false discovery rate).

  python experiments/surprise_test.py          (needs experiments/spotting_test.py's word counts; builds them if missing)"""
import os
import statistics
import sys

import numpy as np
from scipy.stats import nbinom, poisson

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
import spotting_test as st

FLOOR = 5          # a word needs at least this many different accounts in a minute to be considered
MU_FLOOR = 0.2     # a brand-new word is treated as if it normally appears 0.2 times a minute


def surprise(x, mu, var):
    """Chance of >= x posts in a normal minute for this word."""
    mu = max(mu, MU_FLOOR)
    if var <= mu * 1.05:
        return poisson.sf(x - 1, mu)
    r = mu * mu / (var - mu)
    return nbinom.sf(x - 1, r, r / (r + mu))


def detect(minutes, q, streak_need):
    a = config.EWMA_ALPHA
    lam, var, streak, flagged, out = {}, {}, {}, set(), []
    for i, (_, n, counts) in enumerate(minutes):
        if i in st.BAD:
            continue
        corr = 1 - (1 - a) ** max(i, 1)
        terms = set(lam) | set(counts)
        cands = []
        for term in terms:
            x = counts.get(term, 0)
            mu = lam.get(term, 0.0) / corr if i else x
            v = var.get(term, 0.0) / corr if i else x
            if i >= config.WARMUP_MINUTES and x >= FLOOR and x > mu:
                cands.append((surprise(x, mu, v), term))
            new = (1 - a) * lam.get(term, 0.0) + a * x
            if new < config.BASELINE_PRUNE and x == 0:
                lam.pop(term, None); var.pop(term, None)
            else:
                lam[term] = new
                # a spike mustn't teach the word that spikes are normal: cap how much one minute can add
                dev = min(abs(x - mu), 3 * (max(mu, 1) ** 0.5))
                var[term] = (1 - a) * var.get(term, 0.0) + a * dev ** 2
        # Benjamini-Hochberg across every word seen this minute
        m = len(terms)
        cands.sort()
        k_max = 0
        for k, (p, _) in enumerate(cands, 1):
            if p <= q * k / m:
                k_max = k
        sig = {t for _, t in cands[:k_max]}
        for t in list(streak):
            if t not in sig:
                streak.pop(t)
        for t in sig:
            streak[t] = streak.get(t, 0) + 1
            if streak[t] >= streak_need and t not in flagged:
                flagged.add(t)
                out.append((i, t))
    return out


if __name__ == "__main__":
    minutes = st.count_minutes()
    vols = [n for _, n, _ in minutes]
    med = statistics.median(vols)
    st.BAD.update(i for i, n in enumerate(vols) if n > 2.5 * med or n < 0.3 * med)
    st.BAD.update(i + k for i in list(st.BAD) for k in range(1, 4))
    watch = ["doomsday", "#thearchers", "archers"]
    for q, s in [(0.1, 2), (0.1, 1), (0.01, 2)]:
        flags = detect(minutes, q, s)
        rows = [(minutes[i][0], t, *st.lead(minutes, i, t)) for i, t in flags]
        early = [r for r in rows if r[2] >= 5]
        print(f"== Surprise rule, false alarms capped at {q:.0%}, {s} min in a row: {len(rows)} flags, "
              f"{len(early)} spotted 5+ min before their busiest minute"
              + (f", median lead {statistics.median(r[2] for r in rows):.0f} min" if rows else ""))
        for w in watch:
            hit = [r for r in rows if r[1] == w]
            print(f"   {w}: " + (f"spotted {hit[0][0]:%d %b %H:%M}, lead {hit[0][2]:+d} min, busiest ~{hit[0][3]}/min" if hit else "not spotted"))
        for m, t, ld, pk in rows:
            print(f"   {m:%d %b %H:%M}  {t:28.28}  lead {ld:+4d} min  (busiest ~{pk}/min)")
        print(flush=True)
