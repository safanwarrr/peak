"""Scoreboard: run Peak over every saved real post and grade every forecast it would have made.

Step 1 (one pass over the files, in memory): count words per minute, flag spikes with the
same detector as live, group flagged words into trends, and find when each trend peaked.
Step 2 (in parallel): for every minute between a trend's flag and its real peak, run the
same forecaster as live on only the data up to that minute, and grade it with the same
maths as live. The forecaster never sees a minute past "now".

One honest difference from live: live groups words into a trend with AI embeddings; here a
flagged word joins a trend if most of its recent posts also contain one of the trend's words.

Usage: python backtest.py [--db NAME] [--no-save] [FILES...]   (default: every data/raw_*.jsonl)
Replays use --db peak_replay to grade just the replayed file, kept apart from the real scoreboard."""
import glob
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
import numpy as np
from scipy.stats import wilcoxon
import config
import forecast
from counter import MinuteCounter
from detector import SpikeDetector

GAP_MIN = 3                 # a jump this long in the saved posts = Peak was stopped; start fresh
FIZZLE_MAX_EXTRA = 150      # false alarm: peaked by the time it was flagged and stayed this small
PRE = config.FIT_PRE_MINUTES


def utc(m):
    return datetime.fromtimestamp(m * 60, timezone.utc)


def posts(paths):
    for p in paths:
        with open(p) as f:
            for line in f:
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue   # half-written last line of a file still being recorded


def series(store, terms, start, end):
    """Extra-free raw total per minute for these words, minutes start..end (inclusive)."""
    x = np.zeros(end - start + 1)
    for t in terms:
        for m, c in store.get(t, {}).items():
            if start <= m <= end:
                x[m - start] += c
    return x


def joins(term, trend, recent):
    """Does a newly flagged word belong to an open trend? Yes if most of its latest posts
    (same number live embeds) also contain one of the trend's words."""
    mine = [ts for _, _, ts in reversed(recent) if term in ts][:config.POSTS_PER_TREND]
    if not mine:
        return False
    words = {t for t, _ in trend["terms"]}
    return sum(bool(words & set(ts)) for ts in mine) / len(mine) > config.MERGE_SHARE


def scan(paths):
    """Step 1. Returns the trends found, with their words, flag minute and outcome."""
    store, trends, minutes = {}, [], 0
    counter, det, last_m = MinuteCounter(), SpikeDetector(), None

    def close_open(reason):
        for tr in trends:
            if tr["outcome"] is None:
                tr["outcome"] = reason

    for post in posts(paths):
        m_now = post["time_us"] // 60_000_000
        if last_m is not None and m_now - last_m > GAP_MIN:
            close_open("data gap")                      # Peak was off: its trends can't be judged
            counter, det = MinuteCounter(), SpikeDetector()
        last_m = m_now if last_m is None else max(last_m, m_now)
        closed = counter.add(post)
        if not closed:
            continue
        minute = int(closed[0].timestamp() // 60)
        minutes += 1
        for t, c in closed[1].items():
            if c >= config.MIN_COUNT_TO_STORE:           # live only keeps these too
                store.setdefault(t, {})[minute] = c
        flags, _ = det.update(closed[1])
        open_ = [tr for tr in trends if tr["outcome"] is None]
        for f in flags:
            home = next((tr for tr in open_ if joins(f["term"], tr, counter.recent)), None)
            sample = [{"text": p["text"], "labels": p.get("labels", [])}
                      for _, p, ts in reversed(counter.recent) if f["term"] in ts][:config.SAMPLE_POSTS]
            if home:
                home["terms"].append((f["term"], minute))
                home["posts"] = (home["posts"] + sample)[:config.SAMPLE_POSTS * 2]
            else:
                tr = {"id": len(trends), "flag": minute, "terms": [(f["term"], minute)], "outcome": None, "posts": sample}
                trends.append(tr)
                open_.append(tr)
        for tr in open_:
            start = tr["flag"] - PRE
            if minute - tr["flag"] > config.TREND_MAX_AGE_H * 60:
                tr["outcome"] = "expired"
                continue
            raw = series(store, [t for t, _ in tr["terms"]], start, minute)
            x = raw - forecast.baseline(raw)
            peak_i = forecast.resolved_peak(x, max(0, PRE - 5))
            if peak_i is not None:
                tr.update(outcome="resolved", peak=start + peak_i, resolved=minute,
                          extra=float(np.clip(x, 0, None).sum()), series=raw.tolist())
    close_open("still open")
    # keep only the counts the trends need, so step 2's workers get small inputs
    need = {t for tr in trends for t, _ in tr["terms"]}
    return trends, {t: store[t] for t in need if t in store}, minutes / 60


def forecast_trend(tr, store):
    """Step 2 for one resolved trend: a forecast every minute from its flag until its real
    peak, each using only data up to that minute, then graded like live."""
    forecast.rng = np.random.default_rng(tr["id"])     # same answers every run
    start = tr["flag"] - PRE
    rows = []
    for now in range(tr["flag"], tr["peak"]):
        terms = [t for t, added in tr["terms"] if added <= now]
        raw = series(store, terms, start, now)
        fc = forecast.fit(raw - forecast.baseline(raw), len(raw) - 1)
        if fc and fc["confident"]:
            at = lambda t: utc(start) + timedelta(minutes=t)
            rows.append({"made_at": utc(now), "t0_at": at(fc["t0"]), "t0_lo_at": at(fc["t0_lo"]), "t0_hi_at": at(fc["t0_hi"])})
    return tr["id"], forecast.grade(rows, utc(start), utc(tr["peak"]))


# "called it": made at least GOOD_CALL_LEAD min before the real peak, and missed it by at most
# GOOD_CALL_SHARE of that warning time. 10% chosen by experiments/call_threshold.py: on 279
# simulated trends Peak passed 20% vs 10% for a guesser told the typical gap (looser rules: ~1.2x).
GOOD_CALL_SHARE = 0.10
GOOD_CALL_LEAD = 5


def best_call(trend):
    """This trend's earliest forecast that was right (see GOOD_CALL_SHARE, range caught it), or None."""
    sc = trend.get("score") or {}
    actual = sc.get("actual_peak")
    good = []
    for c in sc.get("calls", []):
        lead = (actual - c["made_at"]).total_seconds() / 60
        err = abs((c["t0_at"] - actual).total_seconds()) / 60
        if lead >= GOOD_CALL_LEAD and err <= GOOD_CALL_SHARE * lead and c["t0_lo_at"] <= actual <= c["t0_hi_at"]:
            good.append({**c, "actual": actual, "lead": lead, "err": err})
    return max(good, key=lambda g: g["lead"]) if good else None


def add_titles(trends):
    """Give graded trends an AI title with the same explainer and cache as live (only these few)."""
    from explainer import Explainer
    from db import get_db
    from trends import is_nsfw
    ex = Explainer(cache=get_db().llm_cache)
    for tr in trends:
        if not (tr.get("score") and tr["score"]["n_forecasts"]):
            continue
        posts = tr.get("posts") or []
        info = ex.explain([w for w, _ in tr["terms"]], posts[:config.SAMPLE_POSTS])
        nsfw = posts and sum(map(is_nsfw, posts)) / len(posts) > 0.3
        tr.update(title=info.get("title"), one_line=info.get("one_line"),
                  hidden=bool(nsfw or not info.get("safe_for_demo")))


def summarise(trends, hours):
    """The scoreboard numbers, from per-trend results."""
    graded = [t for t in trends if t.get("score") and t["score"]["n_forecasts"]]
    model = [e for t in graded for e in t["score"]["model_err"]]
    naive = [e for t in graded for e in t["score"]["naive_err"]]
    cover = [c for t in graded for c in t["score"]["covered"]]
    per_m = [t["score"]["median_model_err"] for t in graded]
    per_n = [t["score"]["median_naive_err"] for t in graded]
    p = None
    if len(graded) >= 6 and any(a != b for a, b in zip(per_m, per_n)):
        # one-sided Wilcoxon signed-rank test: are Peak's per-trend errors smaller than naive's?
        p = float(wilcoxon(per_m, per_n, alternative="less").pvalue)
    flagged = len(trends)
    fizzled = sum(t.get("fizzled", False) for t in trends)
    return {
        "hours": round(hours, 1),
        "flagged": flagged,
        "resolved": sum(t["outcome"] == "resolved" for t in trends),
        "expired": sum(t["outcome"] == "expired" for t in trends),
        "open": sum(t["outcome"] in ("still open", "data gap") for t in trends),
        "fizzled": fizzled,
        "false_alarm_rate": fizzled / flagged if flagged else None,
        "graded": len(graded),
        "wins": sum(m < n for m, n in zip(per_m, per_n)),
        "ties": sum(m == n for m, n in zip(per_m, per_n)),
        "losses": sum(m > n for m, n in zip(per_m, per_n)),
        "n_forecasts": len(model),
        "median_model_err": float(np.median(model)) if model else None,
        "median_naive_err": float(np.median(naive)) if naive else None,
        "coverage": float(np.mean(cover)) if cover else None,
        "p_value": p,
        "good_calls": sum(best_call(t) is not None for t in graded),
        "called_it": called_it(graded),
        # replays hide the results until the replay itself has reached this minute (no spoilers)
        "graded_until": utc(max(t["resolved"] for t in graded)) if graded else None,
    }


def called_it(graded):
    """The most impressive fair example for the page: among trends safe to show, the right call
    made furthest ahead of the real peak."""
    best = None
    for t in graded:
        c = best_call(t)
        if c and not t.get("hidden") and (best is None or c["lead"] > best["lead"]):
            best = {**c, "title": t.get("title") or " + ".join(w for w, _ in t["terms"]),
                    "one_line": t.get("one_line"), "terms": [w for w, _ in t["terms"]],
                    "start": utc(t["flag"] - PRE), "series": t["series"], "flag_at": utc(t["flag"])}
    return best


def run(paths, save=True, db_name=None):
    t = time.time()
    trends, store, hours = scan(paths)
    print(f"[backtest] step 1: {hours:.1f} hours of posts, {len(trends)} trends flagged in {time.time() - t:.0f}s")
    todo = [tr for tr in trends if tr["outcome"] == "resolved"]
    with ProcessPoolExecutor() as pool:
        futures = [pool.submit(forecast_trend, tr, {w: store.get(w, {}) for w, _ in tr["terms"]}) for tr in todo]
        for fut in futures:
            i, sc = fut.result()
            trends[i]["score"] = sc
    for tr in trends:
        sc = tr.get("score")
        # false alarm: by the time Peak flagged it, it was already at (or past) its top and it stayed small
        tr["fizzled"] = bool(tr["outcome"] == "resolved" and tr["peak"] <= tr["flag"] and tr["extra"] < FIZZLE_MAX_EXTRA)
        name = " + ".join(w for w, _ in tr["terms"])
        line = f"  {utc(tr['flag']):%d %b %H:%M} {name[:40]:<40} {tr['outcome']}"
        if tr["outcome"] == "resolved":
            line += f", peak {utc(tr['peak']):%H:%M}, {tr['extra']:.0f} extra posts"
            if sc and sc["n_forecasts"]:
                line += f", {sc['n_forecasts']} forecasts: {sc['median_model_err']:.1f} vs naive {sc['median_naive_err']:.1f} min"
            if tr["fizzled"]:
                line += "  [FALSE ALARM]"
        print(line)
    if save and not config.RECORD_ONLY:
        add_titles(trends)
    s = summarise(trends, hours)
    print(f"[backtest] {json.dumps({k: v for k, v in s.items() if k != 'called_it'}, default=str)}  ({time.time() - t:.0f}s)")
    c = s["called_it"]
    if c:
        print(f"[backtest] called it: {c['title']!r}, at {c['made_at']:%H:%M} said {c['t0_at']:%H:%M}, real peak {c['actual']:%H:%M} ({c['lead']:.0f} min ahead, {c['err']:.1f} min off)")
    if save:
        from db import get_db
        db = get_db(db_name)
        docs = [{"_id": f"backtest-{tr['flag']}-{tr['terms'][0][0]}", "terms": [w for w, _ in tr["terms"]],
                 "flagged_at": utc(tr["flag"]), "outcome": tr["outcome"], "fizzled": tr["fizzled"],
                 "peak_at": utc(tr["peak"]) if "peak" in tr else None, "extra_posts": tr.get("extra"),
                 "title": tr.get("title"), "hidden": tr.get("hidden", False), "series": tr.get("series"),
                 **({"score": tr["score"]} if tr.get("score") else {})} for tr in trends]
        db.scoreboard_trends.delete_many({})
        if docs:
            db.scoreboard_trends.insert_many(docs)
        db.scoreboard.replace_one({"_id": "backtest"}, {"_id": "backtest", **s, "files": [os.path.basename(p) for p in paths],
                                   "updated_at": datetime.now(timezone.utc)}, upsert=True)
        print(f"[backtest] saved to Atlas ({db.name}: scoreboard, scoreboard_trends)")
    return trends, s


if __name__ == "__main__":
    args, db_name = sys.argv[1:], None
    if "--db" in args:
        i = args.index("--db")
        db_name = args[i + 1]
        del args[i:i + 2]
    files = [a for a in args if a != "--no-save"] or sorted(glob.glob(os.path.join(config.DATA_DIR, "raw_*.jsonl")))
    run(files, save="--no-save" not in sys.argv, db_name=db_name)
