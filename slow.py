"""Slow-building stories: stories that grow steadily for hours (the House of Lords plan on 18 Dec grew 13x over
4 hours) never look surprising minute to minute, because each word's usual level keeps learning.

1. Poisson CUSUM (Page 1954; the fastest detector of a lasting rise of a given size, for a given false-alarm
   rate): in 10-minute blocks, each word's count is compared with what its slow baseline share of all posts
   predicts (half-life 3 hours, frozen while the word is rising). The running sum of log-likelihood ratios for
   "rate x K" against "rate as usual" is kept; it flags when the sum passes H.
2. Bayesian online changepoint detection (Adams & MacKay 2007) confirms each CUSUM flag: on the word's last
   hours of blocks, the chance its rate changed recently and went up. Too slow for every word, so it only
   checks the few words CUSUM flags.
3. Seasonal baseline (seasonal-naive forecasting): words like "morning" rise every day as another continent wakes
   up, and words like "happy friday" rise every Friday. Each word's share is remembered per hour of the day and
   per hour of the week (seasonal exponential smoothing, the seasonal part of Holt-Winters; data/slow_profile.json,
   kept across restarts), and the expected count is the highest of the slow baseline, what this hour usually has,
   and what this hour of this weekday usually has. The weekly part needs a week of running before it helps.
K and H were chosen on the recordings of 15 and 18 Dec (experiments/slow_test.py)."""
import json
import os
from collections import defaultdict

import numpy as np
from scipy.special import gammaln

BLOCK = 10            # minutes per block
HALF_LIFE = 18        # blocks (3 hours) for the slow baseline share
MIN_EXPECTED = 1.0    # words expected below this many uses a block are too rare to judge slowly
MIN_BLOCK = 12        # and the word needs at least this many uses in the block that tips it over
WARM_BLOCKS = 9       # 90 minutes of history before judging


PROFILE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "slow_profile.json")
PROFILE_RATE = 0.5    # each day's hour counts half: a seasonal baseline that follows the last few days


class SlowDetector:
    def __init__(self, k=3.0, h=40.0, confirm=0.9, profile_file=PROFILE_FILE):
        self.k, self.h, self.confirm = k, h, confirm
        self.a = 1 - 0.5 ** (1 / HALF_LIFE)
        self.share, self.S, self.hist = {}, defaultdict(float), defaultdict(list)
        self.disp = {}       # word -> exponentially weighted dispersion (block variance / mean), for quasi-Poisson
        self.block, self.block_n, self.mins, self.blocks = defaultdict(int), 0, 0, 0
        self.flagged = set()
        self.profile_file = profile_file
        self.profile = {}    # hour of day (str) -> {word: share of posts in that hour}
        if profile_file and os.path.exists(profile_file):
            self.profile = json.load(open(profile_file))
        self.hour, self.weekday, self.hour_counts, self.hour_n = None, None, defaultdict(int), 0

    def _learn_hour(self, minute):
        """Fold the finished hour into its hour-of-day profile ("13") and hour-of-week profile ("w4-13", Friday 13:00)."""
        n = max(self.hour_n, 1)
        new = {t: x / n for t, x in self.hour_counts.items() if x >= 3}
        for key in (str(self.hour), f"w{self.weekday}-{self.hour}"):
            old = self.profile.get(key, {})
            merged = {t: (1 - PROFILE_RATE) * old.get(t, 0.0) + PROFILE_RATE * new.get(t, 0.0) for t in set(old) | set(new)}
            self.profile[key] = {t: round(v, 8) for t, v in merged.items() if v * n >= 1}
        if self.profile_file:
            os.makedirs(os.path.dirname(self.profile_file), exist_ok=True)
            tmp = self.profile_file + ".tmp"
            json.dump(self.profile, open(tmp, "w"))
            os.replace(tmp, self.profile_file)
        self.hour_counts, self.hour_n = defaultdict(int), 0

    def update(self, counts, n_posts, minute=None):
        """Feed one minute. Returns slow flags (at most a few a day) when a 10-minute block closes."""
        for t, x in counts.items():
            self.block[t] += x
        self.block_n += n_posts
        if minute is not None:
            if self.hour is not None and minute.hour != self.hour:
                self._learn_hour(minute)
            self.hour, self.weekday = minute.hour, minute.weekday()
            for t, x in counts.items():
                self.hour_counts[t] += x
            self.hour_n += n_posts
        self.mins += 1
        if self.mins % BLOCK:
            return []
        out = self._close()
        self.block, self.block_n = defaultdict(int), 0
        return out

    def _close(self):
        N, out = max(self.block_n, 1), []
        self.blocks += 1
        lk = np.log(self.k)
        for t in set(self.share) | set(self.block):
            x = self.block.get(t, 0)
            s0 = self.share.get(t)
            if s0 is None:
                if x >= 3:
                    self.share[t] = x / N
                continue
            seasonal = max(self.profile.get(str(self.hour), {}).get(t, 0.0),
                           self.profile.get(f"w{self.weekday}-{self.hour}", {}).get(t, 0.0))
            mu = max(s0, seasonal) * N
            h = self.hist[t]
            h.append((x, N))
            if len(h) > 36:
                del h[0]
            phi = self.disp.get(t, 1.0)
            if mu >= MIN_EXPECTED and self.blocks > WARM_BLOCKS:
                # log-likelihood ratio of "rate x K" vs "usual rate" for this block; quasi-Poisson: divided by the
                # word's own dispersion, so naturally jumpy words (hashtags, greetings) need far more evidence
                self.S[t] = max(0.0, self.S[t] + (x * lk - (self.k - 1) * mu) / phi)
            rising = self.S.get(t, 0) > 0
            # the baseline learns 10x more slowly while the word is rising, so a slow climb isn't absorbed
            a = self.a / 10 if rising else self.a
            self.share[t] = (1 - a) * s0 + a * x / N
            if not rising and mu > 0:
                d = min((x - mu) ** 2 / mu, 25.0)
                r = max(self.a, 1 / len(h))     # plain average until there are enough blocks, then exponential
                self.disp[t] = max(1.0, (1 - r) * self.disp.get(t, d) + r * d)
            if not rising:
                if self.share[t] * N < 0.05 and x == 0:
                    self.share.pop(t); self.S.pop(t, None); self.hist.pop(t, None); self.disp.pop(t, None)
                    continue
            if self.S.get(t, 0) > self.h and x >= MIN_BLOCK and t not in self.flagged:
                p = changepoint_up(h)
                if p >= self.confirm:
                    self.flagged.add(t)
                    out.append({"term": t, "count": int(x), "baseline": round(mu, 2), "kind": "slow",
                                "cusum": round(self.S[t], 1), "p_change": round(p, 3),
                                # noisier than minute spikes (Friday-only words flag until the weekly profile has
                                # learned), so slow stories go to journalists who chose "More" (10%) or "Everything"
                                "level": 0.10, "z": None, "p": 1 - p})
        return out


def changepoint_up(blocks, hazard=1 / 30, a0=1.0):
    """Adams & MacKay online changepoint detection for a Poisson rate with exposure (counts x out of N posts),
    Gamma prior. Returns P(the rate changed within the last 2/3 of the window AND the newest segment's rate is
    higher than the rate before it)."""
    xs = np.array([b[0] for b in blocks], float)
    ns = np.array([b[1] for b in blocks], float)
    T = len(xs)
    if T < 6:
        return 0.0
    b0 = a0 / max(xs.sum() / ns.sum(), 1e-9)      # prior mean = the word's average share over the window
    logR = np.array([0.0])                          # log P(run length = r)
    A, B = np.array([a0]), np.array([b0])           # posterior Gamma(shape, rate) per run length
    for x, n in zip(xs, ns):
        # predictive: negative binomial from Gamma-Poisson with exposure n
        lp = (gammaln(A + x) - gammaln(A) - gammaln(x + 1) + A * np.log(B / (B + n)) + x * np.log(n / (B + n)))
        grow = logR + lp + np.log(1 - hazard)
        cp = np.logaddexp.reduce(logR + lp + np.log(hazard))
        logR = np.r_[cp, grow]
        logR -= np.logaddexp.reduce(logR)
        A, B = np.r_[a0, A + x], np.r_[b0, B + n]
    R = np.exp(logR)
    p = 0.0
    for r in range(1, int(T * 2 / 3) + 1):          # change between 1 block and 2/3 of the window ago
        if r >= T:
            break
        after = xs[-r:].sum() / ns[-r:].sum()
        before = xs[:-r].sum() / ns[:-r].sum()
        if after > 1.5 * before:
            p += R[r]
    return float(p)
