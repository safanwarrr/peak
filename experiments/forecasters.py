"""Candidate forecasters for experiments/bench.py. Each takes the raw per-minute counts from 30 min
before the flag up to now (index `now`) and returns {"t0": predicted peak index, ...} or None."""
import numpy as np
import forecast


def current(raw, now):
    """Peak's forecaster as it is today (confident forecasts only, like the grader uses)."""
    fc = forecast.fit(raw - forecast.baseline(raw), now)
    if fc and fc["confident"]:
        return {"t0": fc["t0"], "t0_curve": fc["t0_curve"], "r": fc["r"], "K": fc["K"], "so_far": fc["so_far"]}
    return None


def _logquad(raw, now, window):
    """Fit log(extra posts per minute) with a downward parabola over the last `window` minutes:
    a bell-shaped burst is a parabola in log scale, and its top is where growth stops."""
    x = np.clip(raw - forecast.baseline(raw), 0, None)
    lo = max(0, now - window + 1)
    t = np.arange(lo, now + 1, dtype=float)
    y = np.log(x[lo:now + 1] + 1)
    w = np.sqrt(x[lo:now + 1] + 1)                  # busier minutes are less noisy in log scale
    if len(t) < 6:
        return None
    a, b, _ = np.polyfit(t - now, y, 2, w=w)
    if a >= -1e-4:
        return None                                  # still speeding up: no top in sight yet
    peak = now - b / (2 * a)
    return {"t0": float(min(max(peak, now), now + 240))}


def logquad10(raw, now):
    return _logquad(raw, now, 10)


def logquad15(raw, now):
    return _logquad(raw, now, 15)


def logquad25(raw, now):
    return _logquad(raw, now, 25)
