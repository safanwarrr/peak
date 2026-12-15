"""Which "Called it" rule separates skill from luck? Measured on simulated trends.

Each simulated trend: a word with a normal level, then a burst that rises to a peak and fades
(often more slowly than it rose, which the forecaster's symmetric curve doesn't assume), with
realistic over-dispersed noise. It is flagged with the live rule, then the real forecaster runs
every minute from the flag to the observed peak, seeing only data up to that minute.

A call "passes" at threshold p if it was made at least 5 min before the real peak and missed by
at most p x (warning time). For each p we compare:
  Peak:  share of trends with at least one passing call
  dumb:  same for a guesser that always says "the peak comes G minutes after the flag", G = the
         typical flag-to-peak gap of the OTHER trends (it knows the typical gap: generous to it)
A good rule: Peak passes often, the dumb guesser rarely.

Usage: python experiments/call_threshold.py [N_TRENDS]"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
import forecast

PRE = config.FIT_PRE_MINUTES
THRESHOLDS = [0.10, 0.15, 0.20, 0.25, 0.30]
MIN_LEAD = 5


def pulse(t, P, t0, r_up, r_down):
    """Peak-shaped rate: logistic-curve slope rising with r_up, fading with r_down, height P at t0."""
    r = np.where(t <= t0, r_up, r_down)
    e = np.exp(-r * (t - t0))
    return P * 4 * e / (1 + e) ** 2


def make_trend(seed):
    g = np.random.default_rng(seed)
    base = g.uniform(3, 25)
    P = g.uniform(20, 160)                     # extra posts per minute at the peak
    rise = g.uniform(8, 45)                    # minutes from burst start to peak
    r_up = g.uniform(0.15, 0.5)
    r_down = r_up * g.uniform(0.3, 1.0)        # fades usually slower than rises
    k = g.uniform(8, 40)                       # noise: smaller k = burstier
    n = PRE + 30 + int(rise) + 80
    t = np.arange(n, dtype=float)
    mean = base + pulse(t, P, PRE + 30 + rise, r_up, r_down)
    x = g.negative_binomial(k, k / (k + mean)).astype(float)   # mean `mean`, extra variance mean^2/k
    return base, x


def true_peak(seed):
    """Minute index (in make_trend's series) where the simulated curve really peaks."""
    g = np.random.default_rng(seed)
    g.uniform(3, 25); g.uniform(20, 160)
    return PRE + 30 + g.uniform(8, 45)


def flag_minute(base, x):
    """Live rule: count >= 15 and z >= 6 two minutes in a row (baseline = the known normal level)."""
    streak = 0
    for i in range(PRE, len(x)):
        z = (x[i] - base) / np.sqrt(base + 1)
        streak = streak + 1 if (x[i] >= config.SPIKE_MIN_COUNT and z >= config.SPIKE_Z) else 0
        if streak >= config.SPIKE_STREAK:
            return i
    return None


def run_trend(seed):
    base, x = make_trend(seed)
    f = flag_minute(base, x)
    if f is None:
        return None
    start = f - PRE
    full = x[start:]
    xx = full - forecast.baseline(full)
    peak_i = forecast.resolved_peak(xx, max(0, PRE - 5))
    if peak_i is None or peak_i <= PRE:
        return {"seed": seed, "gap": 0, "calls": []}      # peaked at or before the flag: nothing to call
    forecast.rng = np.random.default_rng(seed)
    calls = []
    for now in range(PRE, peak_i):                         # index PRE = the flag minute
        raw = full[:now + 1]
        fc = forecast.fit(raw - forecast.baseline(raw), now)
        if fc and fc["confident"]:
            calls.append((now, fc["t0"]))
    return {"seed": seed, "gap": peak_i - PRE, "peak": peak_i, "calls": calls}


def passes(calls, peak, p):
    """calls: (minute made, predicted peak minute). Passes if any call was made >= MIN_LEAD
    before the peak and missed by at most p x that warning time."""
    return any(peak - now >= MIN_LEAD and abs(t0 - peak) <= p * (peak - now) for now, t0 in calls)


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    with ProcessPoolExecutor() as pool:
        res = [r for r in pool.map(run_trend, range(n)) if r]
    graded = [r for r in res if r["calls"]]
    gaps = np.array([r["gap"] for r in graded])
    print(f"{n} simulated trends, {len(res)} flagged, {len(graded)} with forecasts before the peak "
          f"(flag-to-peak gap median {np.median(gaps):.0f} min, range {gaps.min()}-{gaps.max()})")
    model = [abs(t0 - r["peak"]) for r in graded for _, t0 in r["calls"]]
    naive = [r["peak"] - now for r in graded for now, _ in r["calls"]]
    print(f"normal level = {config.BASELINE_PERCENTILE:g}th percentile; median peak-time error "
          f"{np.median(model):.1f} min vs naive {np.median(naive):.1f} min over {len(model)} forecasts")
    print(f"{'rule':>6} {'Peak passes':>12} {'dumb passes':>12}")
    for p in THRESHOLDS:
        peak_ok = dumb_ok = 0
        for i, r in enumerate(graded):
            G = np.median(np.delete(gaps, i))              # typical gap of the other trends
            peak_ok += passes(r["calls"], r["peak"], p)
            # the dumb guesser gets a guess at the same minutes Peak did
            dumb_ok += passes([(now, PRE + G) for now, _ in r["calls"]], r["peak"], p)
        print(f"{p:>6.0%} {peak_ok / len(graded):>12.0%} {dumb_ok / len(graded):>12.0%}")
