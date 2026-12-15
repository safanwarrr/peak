"""Forecaster: fits an S-shaped (logistic) curve to each trend's running total of posts,
predicts when it will peak and how big it gets, with a 90% range from bootstrap refits."""
from datetime import timedelta
import threading
import zlib
import numpy as np
from scipy.optimize import curve_fit
import config

rng = np.random.default_rng(0)


def logistic(t, K, r, t0):
    """Running total at minute t: rises to K, fastest (the peak rate) at t0, steepness r."""
    return K / (1 + np.exp(-r * (t - t0)))


def rate(t, K, r, t0):
    """Posts per minute implied by the logistic curve: its slope, highest at t0."""
    e = np.exp(-r * (t - t0))
    return K * r * e / (1 + e) ** 2


def _best_fit(t, x, starts, bounds):
    """Fit the per-minute rate from a few starting guesses and keep the best. Each minute is
    weighted by its expected noise (bigger counts wobble more), as count data does."""
    sigma = np.sqrt(np.maximum(x, 0) + 9)
    best, best_err = None, np.inf
    for p0 in starts:
        try:
            p, _ = curve_fit(rate, t, x, p0=p0, bounds=bounds, sigma=sigma, maxfev=4000)
        except Exception:
            continue
        err = np.sum(((rate(t, *p) - x) / sigma) ** 2)
        if err < best_err:
            best, best_err = p, err
    return best


def observed_peak(x, start_index):
    """The peak minute as the grader will see it: highest 3-minute average from start_index on."""
    s = np.convolve(x, np.ones(3) / 3, mode="same")
    return start_index + int(np.argmax(s[start_index:]))


def fit(x, t_now):
    """x: extra posts per minute above normal, for minutes 0..len(x)-1. t_now: index of the
    latest minute. Returns dict with K, r, t0 and 90% ranges, or None if not enough data.

    The peak time and its range come from simulation: refit on 100 bootstrap copies of the
    data, play each refit forward with realistic noise, and record where the peak would be
    observed. The forecast is the middle of those, the range is the middle 90%."""
    x = np.asarray(x, dtype=float)
    xc = np.clip(x, 0, None)
    t = np.arange(len(x), dtype=float)
    so_far = float(xc.sum())
    if len(x) < config.FIT_MIN_MINUTES or so_far < config.FIT_MIN_TOTAL:
        return None
    t0_max = t_now + config.FIT_MAX_AHEAD_MIN
    bounds = ([1.0, 0.02, 0.0], [50 * so_far + 200, 2.0, t0_max])
    starts = [[so_far * k, r0, t_now + d] for k in (1.5, 3) for r0 in (0.1, 0.3) for d in (-5, 5, 20)]
    p = _best_fit(t, xc, starts, bounds)
    if p is None:
        return None
    K, r, t0 = p
    confident = bool(t0 < t0_max - 1)   # if the peak sits at the edge we allow, the curve hasn't bent yet
    fitted = rate(t, *p)
    resid = x - fitted
    scale = max(np.mean(np.maximum(fitted, 1)), 1)
    first = max(0, config.FIT_PRE_MINUTES - 5)
    peaks, Ks = [], []
    for _ in range(config.BOOTSTRAP_N):
        xb = np.clip(fitted + rng.choice(resid, size=len(resid), replace=True), 0, None)
        pb = _best_fit(t, xb, [p, [p[0], p[1], t_now + 5]], bounds)
        if pb is None:
            continue
        horizon = int(min(max(pb[2], t_now) + 40, t0_max))
        tf = np.arange(t_now + 1, horizon + 1, dtype=float)
        future = rate(tf, *pb)
        noise = rng.choice(resid, size=len(tf)) * np.sqrt(np.maximum(future, 1) / scale)
        peaks.append(observed_peak(np.r_[x, np.clip(future + noise, 0, None)], first))
        Ks.append(pb[0])
    if len(peaks) < config.BOOTSTRAP_N // 2:
        return None
    # never forecast a peak in the past: an unresolved trend whose top seems behind us is "peaking now".
    # A noisy busy minute often made the simulations say the peak had passed. On 294 simulated trends
    # this cut the average miss from 6.36 to 5.52 min (naive 6.39); see experiments/bench.py.
    point = max(float(np.median(peaks)), float(t_now))
    half = config.MIN_RANGE_HALF_MIN
    return {
        "K": float(K), "r": float(r), "t0": point, "t0_curve": float(t0),
        "t0_lo": float(max(min(np.percentile(peaks, 5), point - half), t_now)),
        "t0_hi": float(max(np.percentile(peaks, 95), point + half)),
        "K_lo": float(min(np.percentile(Ks, 5), K)), "K_hi": float(max(np.percentile(Ks, 95), K)),
        "so_far": so_far, "confident": confident,
    }


def series(db, trend, now):
    """Per-minute total posts for all the trend's words, from FIT_PRE_MINUTES before it was
    flagged up to `now` (minutes without a stored count are 0)."""
    start = trend["created_at"] - timedelta(minutes=config.FIT_PRE_MINUTES)
    n = int((now - start).total_seconds() // 60) + 1
    x = np.zeros(max(n, 0))
    # only words that had joined the trend by `now`, so a forecast never uses a later merge
    tz = lambda d: d if d.tzinfo else d.replace(tzinfo=now.tzinfo)
    terms = [e["term"] for e in trend.get("term_log", []) if tz(e["minute"]) <= now] or trend["terms"]
    for d in db.term_counts.find({"term": {"$in": terms}, "minute": {"$gte": start, "$lte": now}},
                                 {"minute": 1, "count": 1}):
        m = d["minute"] if d["minute"].tzinfo else d["minute"].replace(tzinfo=start.tzinfo)
        i = int((m - start).total_seconds() // 60)
        if 0 <= i < n:
            x[i] += d["count"]
    return start, x


def baseline(x):
    """Normal level before the trend: a low percentile of the pre-flag minutes (see config)."""
    pre = x[:config.FIT_PRE_MINUTES]
    return float(np.percentile(pre, config.BASELINE_PERCENTILE)) if len(pre) else 0.0


def resolved_peak(x, start_index):
    """If the trend is over, return the index of its peak minute, else None.
    Over = after its highest (3-minute smoothed) minute, the rate stayed below
    RESOLVE_FRACTION of that max for RESOLVE_QUIET_MIN minutes."""
    s = np.convolve(x, np.ones(3) / 3, mode="same")
    if len(s) <= start_index:
        return None
    m = start_index + int(np.argmax(s[start_index:]))
    after = s[m + 1:]
    if len(after) >= config.RESOLVE_QUIET_MIN and np.all(after[-config.RESOLVE_QUIET_MIN:] < config.RESOLVE_FRACTION * s[m]):
        return m
    return None


def status(now_i, fc, x):
    """Rising / Peaking / Fading from the forecast, overridden by the data once clearly past the top."""
    s = np.convolve(x, np.ones(3) / 3, mode="same")
    m = int(np.argmax(s))
    if now_i - m >= 5 and s[-1] < 0.6 * s[m]:
        return "Fading"
    if fc is None or not fc["confident"]:
        return "Rising"
    if now_i < fc["t0"] - config.PEAKING_WINDOW_MIN:
        return "Rising"
    if now_i <= fc["t0"] + config.PEAKING_WINDOW_MIN:
        return "Peaking"
    return "Fading"


def template_sentence(fc, start, now):
    """Plain fill-in-the-blanks forecast, always up to date."""
    if fc is None:
        return "Too early to forecast: collecting a few more minutes of data."
    if not fc["confident"]:
        return "Still accelerating: too early to say when it will peak."
    at = lambda t: (start + timedelta(minutes=t)).strftime("%H:%M")
    more = max(fc["K"] - fc["so_far"], 0)
    when = "Peaked" if fc["t0"] < (now - start).total_seconds() / 60 else "Likely to peak"
    tail = "almost over." if when == "Peaked" and more < 20 else f"~{more:,.0f} more posts expected."
    return f"{when} around {at(fc['t0'])} ({at(fc['t0_lo'])} to {at(fc['t0_hi'])}), {tail}"


def score(db, trend, start, peak_i):
    """Grade every confident forecast made before the real peak, against the naive
    'the peak is right now' guess made at the same moment."""
    actual = start + timedelta(minutes=peak_i)
    rows = list(db.forecasts.find({"trend_id": trend["_id"], "confident": True, "made_at": {"$lt": actual}}))
    return grade(rows, start, actual)


def grade(rows, start, actual):
    """The grading maths, shared by live trends and the backtest. rows: confident forecasts
    made before the real peak, each with made_at, t0_at, t0_lo_at, t0_hi_at."""
    mins = lambda a, b: abs((a - b).total_seconds()) / 60
    tz = lambda d: d if d.tzinfo else d.replace(tzinfo=start.tzinfo)
    model = [mins(tz(f["t0_at"]), actual) for f in rows]
    naive = [mins(tz(f["made_at"]), actual) for f in rows]
    covered = [tz(f["t0_lo_at"]) <= actual <= tz(f["t0_hi_at"]) for f in rows]
    return {"actual_peak": actual, "n_forecasts": len(rows),
            "model_err": model, "naive_err": naive, "covered": covered,
            "median_model_err": float(np.median(model)) if model else None,
            "median_naive_err": float(np.median(naive)) if naive else None,
            "coverage": float(np.mean(covered)) if covered else None,
            # each forecast's own details, so a good call can be shown later with its timestamps
            "calls": [{k: tz(f[k]) for k in ("made_at", "t0_at", "t0_lo_at", "t0_hi_at")} for f in rows]}


def _ai_sentence(db, explainer, trend_id, title, now, fit_, st):
    """Ask the AI for the forecast sentence without holding up the next forecast (it takes a few seconds)."""
    try:
        s = explainer.forecast_sentence(title, now, fit_, st)
    except Exception as e:
        print(f"[forecast] AI sentence failed: {e!r}")
        return
    if s:
        # remember which forecast the AI was describing, so the page can tell when it's out of date;
        # only save it if the trend is still before its peak by the time the answer arrives
        db.trends.update_one({"_id": trend_id, "status_label": {"$in": ["Rising", "Peaking"]}}, {"$set": {
            "ai_sentence": s, "ai_t0": fit_["t0"], "ai_more": max(fit_["K"] - fit_["so_far"], 0)}})


def run_all(db, now, explainer=None):
    """Called once per minute (with the latest finished minute): forecast, label and,
    when finished, resolve and score every live trend."""
    # only trends already found by `now` (a replay's forecaster can be working on an older minute)
    for trend in db.trends.find({"status": {"$nin": ["resolved", "expired"]}, "created_at": {"$lte": now}}):
        start, raw = series(db, trend, now)
        if len(raw) == 0:
            continue
        base = baseline(raw)
        x = raw - base
        now_i = len(x) - 1
        at = lambda t: start + timedelta(minutes=float(t))

        if now - trend["created_at"] > timedelta(hours=config.TREND_MAX_AGE_H):
            db.trends.update_one({"_id": trend["_id"]}, {"$set": {"status": "expired"}})
            continue

        peak_i = resolved_peak(x, max(0, config.FIT_PRE_MINUTES - 5))
        if peak_i is not None:
            sc = score(db, trend, start, peak_i)
            db.trends.update_one({"_id": trend["_id"]}, {"$set": {
                "status": "resolved", "resolved_at": now, "score": sc,
                "sentence": f"Peaked at {sc['actual_peak']:%H:%M}."}})
            print(f"[forecast] '{trend.get('title') or trend['terms'][0]}' RESOLVED: peak {sc['actual_peak']:%H:%M}, "
                  f"{sc['n_forecasts']} forecasts, median error {sc['median_model_err']} min vs naive {sc['median_naive_err']} min")
            continue

        global rng
        # the same trend at the same minute always gets the same random draws, so replays repeat exactly
        rng = np.random.default_rng(zlib.crc32(f"{trend['created_at']:%Y%m%d%H%M}|{now:%Y%m%d%H%M}".encode()))
        fc = fit(x, now_i)
        st = status(now_i, fc, x)
        update = {"status_label": st, "baseline_per_min": base, "fit_start": start,
                  "template_sentence": template_sentence(fc, start, now)}
        if fc:
            update["fit"] = {**fc, "t0_at": at(fc["t0"]), "t0_lo_at": at(fc["t0_lo"]), "t0_hi_at": at(fc["t0_hi"])}
            db.forecasts.insert_one({"trend_id": trend["_id"], "made_at": now, **update["fit"]})
            last = trend.get("ai_sentence_at")
            last = last.replace(tzinfo=now.tzinfo) if last and not last.tzinfo else last
            # the AI only rewrites while the peak is still ahead; after that the template says it all
            if explainer and fc["confident"] and st in ("Rising", "Peaking") and (not last or now - last >= timedelta(minutes=config.FORECAST_SENTENCE_EVERY_MIN)):
                update["ai_sentence_at"] = now   # claim this slot now; the AI call runs on the side
                threading.Thread(target=_ai_sentence, daemon=True, args=(
                    db, explainer, trend["_id"], trend.get("title") or trend["terms"][0], now, update["fit"], st)).start()
        ops = {"$set": update}
        if st not in ("Rising", "Peaking"):
            ops["$unset"] = {"ai_sentence": "", "ai_t0": "", "ai_more": ""}   # past the peak: the always-current template takes over
        db.trends.update_one({"_id": trend["_id"]}, ops)
