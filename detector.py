"""Spotting: every word, every minute, gets a surprise score, and only the most surprising words are flagged.

- Each word has a usual level AND usual ups and downs, both learned continuously from its own history
  (exponentially weighted, at a learning speed picked from recorded data by learn_settings.py).
- Surprise = the chance of seeing at least this many different accounts use the word in a normal minute for
  it (negative binomial: a Poisson count whose spread is the word's own; plain Poisson when it is steady).
- Across all words seen that minute, Benjamini-Hochberg keeps only as many as holds the expected share of
  false alarms at q. Peak checks three q levels at once; each flag records the strictest it passed, so every
  journalist can choose their own sensitivity: 1% ("only the sure ones", the default), 10% ("more"),
  25% ("everything"). The website shows the 1% stories.
- A word is flagged once it passes for `streak` minutes in a row (also picked from recorded data).
- A word learns its usual ups and downs 10x more slowly from minutes that already look surprising for it
  (p < 5%), so a slow rise isn't learned as "normal wobble" before it's flagged (mode "slow_var"; without it
  the slow-rising Northern Lights clip was never flagged)."""
import json
import math
import os

import numpy as np
from scipy.stats import nbinom, poisson

import config

LEVELS = (0.01, 0.10, 0.25)          # the sensitivity choices offered to journalists
SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "learned_settings.json")
DEFAULTS = {"alpha": config.EWMA_ALPHA, "new_word_rate": 0.2, "streak": 2, "mode": "slow_var"}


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
        self.mode = s.get("mode", "normal")
        self.lam = {}          # term -> exponentially weighted mean count per minute (raw, bias-corrected on read)
        self.var = {}          # term -> exponentially weighted spread around that mean
        self.streak = {}       # term -> (minutes in a row significant at the loosest level, strictest level seen)
        self.flagged = set()
        self.minutes = 0
        self.on_the = {}       # term -> recent (hour, minute past the hour) it was significant: spots clock bots

    @property
    def warming_up(self):
        return self.minutes < config.WARMUP_MINUTES

    def baseline(self, term):
        corr = 1 - (1 - self.alpha) ** max(self.minutes, 1)
        return self.lam.get(term, 0.0) / corr

    def usual(self, term):
        """(usual uses per minute, usual spread per minute) for a word, bias-corrected."""
        corr = 1 - (1 - self.alpha) ** max(self.minutes, 1)
        return self.lam.get(term, 0.0) / corr, self.var.get(term, 0.0) / corr

    def update(self, counts, minute=None):
        """Feed one finished minute. Returns (new_flags, top_by_z)."""
        a = self.alpha
        corr = 1 - (1 - a) ** max(self.minutes, 1)
        terms = list(set(self.lam) | set(counts))
        xs = np.array([counts.get(t, 0) for t in terms], dtype=float)
        if self.minutes:
            mus = np.array([self.lam.get(t, 0.0) for t in terms]) / corr
            vs = np.array([self.var.get(t, 0.0) for t in terms]) / corr
        else:
            mus, vs = xs.copy(), xs.copy()
        ci = np.nonzero((xs >= 2) & (xs > mus))[0]
        cand = [terms[i] for i in ci]
        cx, cmu, cvar = xs[ci], np.maximum(mus[ci], self.new_rate), vs[ci]
        p = surprise(cx, cmu, cvar) if len(ci) else np.array([])
        # a word doesn't learn from a minute that already looks surprising for it (p < 5%), or a slow rise
        # would be absorbed into its "normal" before it's ever flagged; it still catches up, 10x more slowly
        rate = np.full(len(terms), a)
        vrate = np.full(len(terms), a)
        if self.mode in ("slow_both", "slow_var") and not self.warming_up:
            vrate[ci[p < 0.05]] = a / 10
            if self.mode == "slow_both":
                rate[ci[p < 0.05]] = a / 10
        scored = []
        for j, term in enumerate(terms):
            x, mu = xs[j], mus[j]
            if x >= config.RISING_MIN_COUNT:
                scored.append(((x - mu) / math.sqrt(max(vs[j], mu) + 1), term, int(x), mu))
            r = rate[j]
            new = (1 - r) * self.lam.get(term, 0.0) + r * x
            if new < config.BASELINE_PRUNE and x == 0:
                self.lam.pop(term, None); self.var.pop(term, None)
            else:
                # bias correction assumes the normal speed; the slower one only applies on rare surprising minutes
                self.lam[term] = new
                # a spike mustn't teach the word that spikes are normal: cap what one minute can add
                dev = min(abs(x - mu), 3 * math.sqrt(max(mu, 1)))
                vr = vrate[j]
                self.var[term] = (1 - vr) * self.var.get(term, 0.0) + vr * dev * dev
        cx, cmu, cvar = list(cx), list(cmu), list(cvar)

        new_flags = []
        level_of = {}
        if not self.warming_up and cand:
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
                    new_flags.append({"term": t, "count": int(cx[i]), "baseline": round(float(mu), 2),
                                      "z": round((cx[i] - mu) / math.sqrt(max(cvar[i], mu) + 1), 1),
                                      "p": float(p[i]), "level": best})
        self.minutes += 1
        new_flags.sort(key=lambda f: (f["p"], f["term"]))
        # the "rising now" strip: only words that pass Benjamini-Hochberg this minute (at the loosest level, 25%),
        # rarest first (lowest usual level = highest inverse document frequency), so it shows telling words, not
        # common ones that are a little up. Empty when nothing is significantly up ("All quiet").
        # Words that were also significant at this same minute past the hour in 2+ of the last 6 hours post on a
        # schedule (clock bots, the junk filter's rule), so they're left out.
        sig = set(level_of)
        if minute is not None:
            hour_no = int(minute.timestamp() // 3600)
            for t in sig:
                past = [h for h, m in self.on_the.get(t, []) if m == minute.minute and hour_no - 6 <= h < hour_no]
                self.on_the.setdefault(t, []).append((hour_no, minute.minute))
                self.on_the[t] = self.on_the[t][-50:]
                if len(past) >= 2:
                    sig = sig - {t}
        rising = sorted((r for r in scored if r[1] in sig), key=lambda r: (r[3], -r[0]))
        return new_flags, rising[:config.RISING_TOP_N]
