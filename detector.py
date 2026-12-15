"""Spike detection: a per-term rolling baseline (exponentially weighted mean) and a z-score."""
import math
import config


class SpikeDetector:
    def __init__(self):
        self.lam = {}          # term -> raw exponentially weighted mean count per minute
        self.streak = {}       # term -> minutes in a row above threshold
        self.flagged = set()   # terms already flagged (so we flag each once)
        self.minutes = 0       # minutes of data seen so far

    @property
    def warming_up(self):
        return self.minutes < config.WARMUP_MINUTES

    def baseline(self, term):
        """Bias-corrected baseline: without this, every baseline starts near 0 and the
        first minutes after warm-up would flag ordinary words like 'love'."""
        a = config.EWMA_ALPHA
        corr = 1 - (1 - a) ** max(self.minutes, 1)
        return self.lam.get(term, 0.0) / corr

    def zscore(self, x, lam):
        return (x - lam) / math.sqrt(lam + 1)

    def update(self, counts):
        """Feed one finished minute. Returns (new_flags, top_by_z)."""
        a = config.EWMA_ALPHA
        new_flags, scored = [], []
        for term in set(self.lam) | set(counts):
            x = counts.get(term, 0)
            lam = self.baseline(term) if self.minutes else x
            z = self.zscore(x, lam)
            if x >= config.RISING_MIN_COUNT:
                scored.append((z, term, x, lam))
            if not self.warming_up and x >= config.SPIKE_MIN_COUNT and z >= config.SPIKE_Z:
                self.streak[term] = self.streak.get(term, 0) + 1
                if self.streak[term] >= config.SPIKE_STREAK and term not in self.flagged:
                    self.flagged.add(term)
                    new_flags.append({"term": term, "count": x, "baseline": round(lam, 2), "z": round(z, 1)})
            else:
                self.streak.pop(term, None)
            new = (1 - a) * self.lam.get(term, 0.0) + a * x
            if new < config.BASELINE_PRUNE and x == 0:
                self.lam.pop(term, None)
            else:
                self.lam[term] = new
        self.minutes += 1
        # strongest first, then alphabetical: the same order every run (Python's set order changes per run)
        new_flags.sort(key=lambda f: (-f["z"], f["term"]))
        scored.sort(reverse=True)
        return new_flags, scored[:config.RISING_TOP_N]
