"""NOT USED BY PEAK (tested 18 Dec 2026): without sample splitting it flagged 173 groups a day (146 shown), mostly
thread chatter and templated spam; with sample splitting 33 a day, mostly market-report spam, and it lost the
Japan quake. The slow detector (slow.py) catches the quake instead. Kept for the record.

Stories split across several words: an earthquake can show up as "earthquake", "tsunami" and "hokkaido", each
too small to pass alone. Every minute, over the last 10 minutes:
1. Candidates: words used at least twice their usual rate.
2. Word graph: two candidates are linked when they appear in the same posts more often than chance
   (hypergeometric test, Benjamini-Hochberg at 1% across all pairs), weighted by normalised PMI.
3. Communities: Louvain modularity clustering (networkx; Leiden needs a C library, Louvain is the same idea).
4. Each group's posts (any of its words, one per account) are tested against what its words usually bring in
   together (negative binomial, with the words' own minute-to-minute spread added up, as the single-word
   detector does). The usual counts can't simply be added up, since one post often uses several of the
   words, so their sum is scaled by the overlap seen now (accounts using any word / word uses added up).
   Sample splitting (selective inference): the words and groups are picked from the older 5 minutes of the
   window and tested on the newer 5 minutes, so picking words *because* they are up can't fake a result, and a
   one-off burst around a single post has to keep going to count. The family for Benjamini-Hochberg is every
   word the spike detector tested this minute, so a group must be as surprising as a single word would need. At least 15 accounts, the same floor as a single word.
   A group that passes is flagged under its most-used word."""
import math
from collections import Counter, defaultdict

import networkx as nx
import numpy as np
from scipy.stats import hypergeom

from detector import surprise

from detector import bh_cutoff

WINDOW_MIN = 10
MIN_WORD = 4          # uses in 5 minutes before a word can join a group
MIN_PAIR = 3          # posts sharing both words


MIN_ACCOUNTS = 15     # same floor as a single word (config.SPIKE_MIN_COUNT)


def find_groups(recent, usual, flagged, now_us, n_words_tested, q=0.01, max_words=400):
    """recent: (time_us, post, terms) for the last few minutes; usual(term) -> (uses per minute, spread).
    Returns flags: {term, terms, count, baseline, p, level, kind: 'group'}."""
    since, half = now_us - WINDOW_MIN * 60_000_000, now_us - WINDOW_MIN * 30_000_000
    window = [(p["did"], set(ts)) for t, p, ts in recent if since <= t < half]     # pick groups here
    test = [(p["did"], set(ts)) for t, p, ts in recent if t >= half]               # and test them here
    N = len(window)
    span = WINDOW_MIN / 2
    if N < 100:
        return []
    baseline = lambda t: usual(t)[0]
    uses = Counter()
    for did, ts in window:
        uses.update(ts)
    cand = {t: x for t, x in uses.items() if x >= MIN_WORD and x >= 2 * span * max(baseline(t), 0.05)}
    if len(cand) < 2:
        return []
    cand = dict(sorted(cand.items(), key=lambda kv: -kv[1] / max(baseline(kv[0]), 0.05))[:max_words])
    pairs = Counter()
    for did, ts in window:
        c = sorted(ts & cand.keys())
        for i in range(len(c)):
            for j in range(i + 1, len(c)):
                pairs[(c[i], c[j])] += 1
    edges = [(a, b, n) for (a, b), n in pairs.items() if n >= MIN_PAIR]
    if not edges:
        return []
    # hypergeometric: chance of >= n shared posts if b's posts were spread at random among the N
    ps = np.array([hypergeom.sf(n - 1, N, cand[a], cand[b]) for a, b, n in edges])
    keep = np.argsort(ps)[:bh_cutoff(np.sort(ps), len(ps), q)]
    g = nx.Graph()
    for i in keep:
        a, b, n = edges[i]
        pmi = math.log(n * N / (cand[a] * cand[b]))
        g.add_edge(a, b, weight=max(pmi / -math.log(n / N), 0.01))     # normalised PMI in (0, 1]
    if g.number_of_edges() == 0:
        return []
    groups = [c for c in nx.community.louvain_communities(g, weight="weight", seed=0) if len(c) >= 2]
    out = []
    for grp in groups:
        if grp & flagged:
            continue        # already a story: the merger will add its words
        accts = {did for did, ts in test if ts & grp}
        x = len(accts)
        uses_b = sum(1 for did, ts in test for t in ts & grp)
        if x < MIN_ACCOUNTS or not uses_b:
            continue
        overlap = x / uses_b
        mu = overlap * sum(span * max(baseline(t), 0.05) for t in grp)
        var = overlap ** 2 * sum(span * max(usual(t)[1], usual(t)[0], 0.05) for t in grp)
        p = float(surprise([x], [mu], [max(var, mu)])[0])
        top = max(grp, key=lambda t: cand[t])
        out.append({"term": top, "terms": sorted(grp, key=lambda t: -cand[t]), "count": x,
                    "baseline": round(mu, 1), "p": p, "z": None, "kind": "group"})
    if not out:
        return []
    ps = np.array([f["p"] for f in out])
    k = bh_cutoff(np.sort(ps), max(n_words_tested, len(ps)), q)
    cut = np.sort(ps)[k - 1] if k else -1
    res = [dict(f, level=0.01) for f in out if f["p"] <= cut]
    return res
