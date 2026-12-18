"""Spotting: every word, every minute, gets a surprise score, and only the most surprising words are flagged.

- Each word has a usual level AND usual ups and downs, both learned continuously from its own history
  (exponentially weighted, at a learning speed picked from recorded data by learn_settings.py).
- Surprise = the chance of seeing at least this many different accounts use the word in a normal minute for
  it (negative binomial: a Poisson count whose spread is the word's own; plain Poisson when it is steady).
- Across all words seen that minute, Benjamini-Hochberg keeps only as many as holds the expected share of
  false alarms at q. Peak checks three q levels at once; each flag records the strictest it passed, so every
  journalist can choose their own sensitivity: 1% ("only the sure ones"), 10% (balanced), 25% ("everything").
- A word is flagged once it passes for `streak` minutes in a row (also picked from recorded data)."""
import json
import math
import os

import numpy as np
from scipy.stats import nbinom, poisson

import config

LEVELS = (0.01, 0.10, 0.25)          # the sensitivity choices offered to journalists
SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "learned_settings.json")
DEFAULTS = {"alpha": config.EWMA_ALPHA, "new_word_rate": 0.2, "streak": 2}


def learned():
    s = dict(DEFAULTS)
    if os.path.exists(SETTINGS_FILE):
        s.update({k: v for k, v in json.load(open(SETTINGS_FILE)).items() if k in DEFAULTS})
    return s


def surprise(x, mu, var):
    """Vectorised: chance of >= x in a normal minute, for arrays of counts, usual levels and usual spreads."""
    x, mu, var = (np.asarray(a, dtype=float) for a in (x, mu, var))
    p = poisson.sf(x - 1, mu)
    over = var > mu * 1.05
    if over.any():
        r = mu[over] ** 2 / (var[over] - mu[over])
        p[over] = nbinom.sf(x[over] - 1, r, r / (r + mu[over]))
    return p


def bh_cutoff(p_sorted, m, q):
    """Benjamini-Hochberg: how many of the smallest p-values are significant at false discovery rate q."""
    k = np.arange(1, len(p_sorted) + 1)
    ok = np.nonzero(p_sorted <= q * k / m)[0]
    return int(ok[-1]) + 1 if len(ok) else 0


class SpikeDetector:
    def __init__(self, settings=None):
        s = settings or learned()
        self.alpha, self.new_rate, self.need = s["alpha"], s["new_word_rate"], int(s["streak"])
        self.lam = {}          # term -> exponentially weighted mean count per minute (raw, bias-corrected on read)
        self.var = {}          # term -> exponentially weighted spread around that mean
        self.streak = {}       # term -> (minutes in a row significant at the loosest level, strictest level seen)
        self.flagged = set()
        self.minutes = 0

    @property
    def warming_up(self):
        return self.minutes < config.WARMUP_MINUTES

    def baseline(self, term):
        corr = 1 - (1 - self.alpha) ** max(self.minutes, 1)
        return self.lam.get(term, 0.0) / corr

    def update(self, counts):
        """Feed one finished minute. Returns (new_flags, top_by_z)."""
        a = self.alpha
        corr = 1 - (1 - a) ** max(self.minutes, 1)
        terms = set(self.lam) | set(counts)
        cand, cx, cmu, cvar, scored = [], [], [], [], []
        for term in terms:
            x = counts.get(term, 0)
            mu = self.lam.get(term, 0.0) / corr if self.minutes else x
            v = self.var.get(term, 0.0) / corr if self.minutes else x
            if x >= 2 and x > mu:
                cand.append(term); cx.append(x); cmu.append(max(mu, self.new_rate)); cvar.append(v)
            if x >= config.RISING_MIN_COUNT:
                scored.append(((x - mu) / math.sqrt(max(v, mu) + 1), term, x, mu))
            new = (1 - a) * self.lam.get(term, 0.0) + a * x
            if new < config.BASELINE_PRUNE and x == 0:
                self.lam.pop(term, None); self.var.pop(term, None)
            else:
                self.lam[term] = new
                # a spike mustn't teach the word that spikes are normal: cap what one minute can add
                dev = min(abs(x - mu), 3 * math.sqrt(max(mu, 1)))
                self.var[term] = (1 - a) * self.var.get(term, 0.0) + a * dev * dev

        new_flags = []
        if not self.warming_up and cand:
            p = surprise(cx, cmu, cvar)
            order = np.argsort(p)
            ps = p[order]
            m = len(terms)
            level_of = {}
            for q in sorted(LEVELS, reverse=True):          # loosest first, stricter levels overwrite
                for idx in order[:bh_cutoff(ps, m, q)]:
                    level_of[cand[idx]] = q
            for t in list(self.streak):
                if t not in level_of:
                    self.streak.pop(t)
            for i, t in enumerate(cand):
                if t not in level_of:
                    continue
                n, best = self.streak.get(t, (0, 1.0))
                n, best = n + 1, min(best, level_of[t])
                self.streak[t] = (n, best)
                if n >= self.need and t not in self.flagged:
                    self.flagged.add(t)
                    mu = cmu[i]
                    new_flags.append({"term": t, "count": cx[i], "baseline": round(mu, 2),
                                      "z": round((cx[i] - mu) / math.sqrt(max(cvar[i], mu) + 1), 1),
                                      "p": float(p[i]), "level": best})
        self.minutes += 1
        new_flags.sort(key=lambda f: (f["p"], f["term"]))
        scored.sort(reverse=True)
        return new_flags, scored[:config.RISING_TOP_N]
