"""Forecaster test bench: run a forecaster on simulated trends and save every forecast, so
different forecasters can be compared fairly (and analysed without re-running the slow fits).

Seeds 0-299 are the TUNING set; 1000-1299 the CHECK set, only used to confirm a final choice.

Usage: python experiments/bench.py NAME [tune|check]    (NAME: a forecaster in experiments/forecasters.py)
Saves experiments/results/NAME_SET.pkl and prints a summary."""
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config
import forecast
from call_threshold import make_trend, flag_minute, true_peak

PRE = config.FIT_PRE_MINUTES
SETS = {"tune": range(0, 300), "check": range(1000, 1300)}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")


def run_trend(args):
    name, seed = args
    import forecasters
    predict = getattr(forecasters, name)
    base, x = make_trend(seed)
    f = flag_minute(base, x)
    if f is None:
        return None
    full = x[f - PRE:]
    xx = full - forecast.baseline(full)
    peak_i = forecast.resolved_peak(xx, max(0, PRE - 5))     # the real peak, as the grader sees it
    if peak_i is None:
        return None
    forecast.rng = np.random.default_rng(seed)
    calls = []
    for now in range(PRE, peak_i):
        out = predict(full[:now + 1], now)
        if out is not None:
            calls.append({"now": now, **out})
    # where the noise-free curve peaks, in the same minute numbering: the best any forecaster could say
    return {"seed": seed, "peak": peak_i, "flag": PRE, "calls": calls, "true_peak": true_peak(seed) - (f - PRE)}


def summary(res):
    c = [(r["peak"], k) for r in res for k in r["calls"]]
    if not c:
        return "no forecasts"
    err = np.array([k["t0"] - p for p, k in c])            # signed: negative = too early
    lead = np.array([p - k["now"] for p, k in c])
    model, naive = np.median(np.abs(err)), np.median(lead)
    called = sum(any(p - k["now"] >= 5 and abs(k["t0"] - p) <= 0.10 * (p - k["now"]) for k in r["calls"])
                 for r in res for p in [r["peak"]]) / len(res)
    wins = np.mean(np.abs(err) < lead)
    fl = [abs(r["true_peak"] - r["peak"]) for r in res for _ in r["calls"] if r.get("true_peak") is not None]
    floor = f"{np.median(fl):.1f} min" if fl else "n/a"
    lines = [f"{len(res)} trends, {len(c)} forecasts: median miss {model:.1f} min vs naive {naive:.1f}; "
             f"beats naive on {wins:.0%} of forecasts; median signed error {np.median(err):+.1f} (neg = too early); "
             f"Called it (10%) on {called:.0%} of trends; "
             f"noise floor (knowing the true curve) {floor}"]
    # fair score: every minute from flag to peak; where the method gives no forecast, Peak shows none,
    # so count it as the naive guess ("peaking now")
    allm = []
    for r in res:
        by = {k["now"]: k["t0"] for k in r["calls"]}
        allm += [abs(by.get(now, now) - r["peak"]) for now in range(r["flag"], r["peak"])]
    naive_all = [r["peak"] - now for r in res for now in range(r["flag"], r["peak"])]
    lines.append(f"   every minute (no forecast = naive): mean miss {np.mean(allm):.2f} min, median {np.median(allm):.1f}"
                 f"  |  naive alone: mean {np.mean(naive_all):.2f}, median {np.median(naive_all):.1f}")
    for lo, hi in ((1, 3), (3, 6), (6, 10), (10, 20), (20, 999)):
        m = (lead >= lo) & (lead < hi)
        if m.any():
            lines.append(f"   {lo:>2}-{hi if hi < 999 else '':<3} min before peak: {m.sum():>4} forecasts, miss {np.median(np.abs(err[m])):.1f} "
                         f"vs naive {np.median(lead[m]):.1f}, signed {np.median(err[m]):+.1f}")
    return "\n".join(lines)


if __name__ == "__main__":
    name, which = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "tune")
    with ProcessPoolExecutor() as pool:
        res = [r for r in pool.map(run_trend, [(name, s) for s in SETS[which]]) if r]
    os.makedirs(OUT, exist_ok=True)
    pickle.dump(res, open(os.path.join(OUT, f"{name}_{which}.pkl"), "wb"))
    print(f"[{name} / {which}] " + summary(res))
