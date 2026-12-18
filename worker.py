"""The Peak worker: ingest -> count -> detect -> (later: agents, forecast, score)."""
import argparse
import asyncio
import json
import os
import queue
import threading
import time
from datetime import datetime, timezone
from db import get_db, retry
from counter import MinuteCounter
from detector import SpikeDetector
import slow
from rawlog import RawLog
import clips
import forecast
import config
import jetstream
import store
import trends
import alerts
import newsrooms


async def replay(path, speed):
    """Feed posts from a saved jsonl file, keeping their original spacing divided by `speed`
    (speed 0 = as fast as possible). Demo pacing when the file has a spike in it:
    top speed through the quiet part, `speed` from the spike through its rise and fade (one speed,
    so the fade looks as long as it really was next to the rise), then REPLAY_TURBO_SPEED.
    The pacing looks ahead in the file; the forecaster never does."""
    from fastforward import scan
    plan = scan(path) if speed > 0 else {}
    flag_us, peak_us = plan.get("first_flag_us"), plan.get("peak_us")
    if flag_us:
        # normal speed from a minute before the word first shows in "Rising right now", so the build-up is seen
        slow_from = (plan.get("rising_us") or flag_us) - config.FASTFORWARD_LEAD_MIN * 60_000_000
        turbo_from = max(peak_us or 0, flag_us) + config.REPLAY_AFTER_PEAK_MIN * 60_000_000
        print(f"[replay] top speed to just before '{plan['term']}' starts rising, {speed:g}x through its rise and "
              f"fade, then {config.REPLAY_TURBO_SPEED:g}x for the rest of the file")
    prev, n = None, 0
    with open(path) as f:
        for line in f:
            post = json.loads(line)
            t = post["time_us"]
            pace = speed
            if flag_us:
                pace = 0 if t < slow_from else (speed if t < turbo_from else config.REPLAY_TURBO_SPEED)
            if prev is not None and pace > 0:
                gap = (t - prev) / 1e6 / pace
                if gap > 0.001:
                    await asyncio.sleep(min(gap, 5))
            else:
                n += 1
                if n % 2000 == 0:
                    await asyncio.sleep(0)  # let the rest of the worker run
            prev = t
            yield None, post


async def run(args):
    # replays go to a separate database so they never mix with live data
    db = get_db(config.MONGODB_DB + '_replay' if args.replay else None)
    if args.replay:
        store.reset_replay(db)
    store.setup(db, expire=not args.replay)
    counter, detector = MinuteCounter(), SpikeDetector()
    # slow-building stories (CUSUM + changepoint); a replay doesn't teach the hour-of-day profile
    slow_det = slow.SlowDetector(profile_file=None if args.replay else slow.PROFILE_FILE)
    placed = Placed()
    may_skip = lambda minute: True
    if args.replay and args.speed > 0:
        from fastforward import scan
        plan = scan(args.replay)
        if plan.get("first_flag_us"):
            turbo_us = max(plan.get("peak_us") or 0, plan["first_flag_us"]) + config.REPLAY_AFTER_PEAK_MIN * 60_000_000
            may_skip = lambda minute: minute.timestamp() * 1e6 >= turbo_us
    flag_q, forecast_q = start_agents(db, placed, may_skip)
    write_q = start_writer(db, forecast_q)
    outlets = newsrooms.start(db, expire=not args.replay)
    jetstream.KEEP_DIDS.update(outlets.dids)
    if not config.RECORD_ONLY:
        alerts.start(db, bool(args.replay))
    raw = None if args.replay else RawLog()
    source = replay(args.replay, args.speed) if args.replay else jetstream.stream()
    started = time.time()
    print(f"[worker] {'replaying ' + args.replay if args.replay else 'live'}; "
          f"warming up for {config.WARMUP_MINUTES} min")

    async for _, post in source:
        if raw:
            raw.write(post)
        outlets.see(post)
        if post.get("lang_ok") is False:
            continue
        closed = counter.add(post)
        if not closed:
            continue
        if raw:
            raw.flush()
        minute, counts, n_posts = closed
        lag = time.time() - post["time_us"] / 1e6
        flags, top = detector.update(counts, minute)
        slow_flags = slow_det.update(counts, n_posts, minute)
        if not detector.warming_up:
            flags += [f for f in slow_flags if f["term"] not in detector.flagged]

        print(f"[{minute:%H:%M}] {n_posts} posts ({n_posts/60:.1f}/s), {len(counts)} terms, "
              f"{len(detector.lam)} baselines, lag {lag:.1f}s"
              + (f", t+{time.time() - started:.0f}s" if args.replay else "")
              + (f", WARMING UP ({config.WARMUP_MINUTES - detector.minutes} min left)" if detector.warming_up else ""))
        print("         top z: " + ", ".join(f"{t}={x} (base {l:.1f}, z {z:.1f})" for z, t, x, l in top[:3]))
        for f in flags:
            if f.get("kind") == "slow":
                print(f"  >>> SLOW RISE: '{f['term']}' {f['count']} in 10 min vs usual {f['baseline']} (CUSUM {f['cusum']}, P(change) {f['p_change']})")
            else:
                print(f"  >>> SPIKE: '{f['term']}' {f['count']}/min vs baseline {f['baseline']} (z={f['z']})")
            placed.add(minute)
            flag_q.put((f, list(counter.recent), minute))  # handled one at a time in the agent thread

        status = {
            "updated_at": datetime.now(timezone.utc), "started_at": datetime.fromtimestamp(started, timezone.utc),
            "minute": minute, "posts_per_sec": round(n_posts / 60, 1), "warming_up": detector.warming_up,
            "warmup_left_min": max(0, config.WARMUP_MINUTES - detector.minutes),
            "flagged": sorted(detector.flagged), "replay": bool(args.replay), "replay_file": os.path.basename(args.replay or ""), "baselines": len(detector.lam),
            "record_only": config.RECORD_ONLY,
            "rising": [{"term": t, "count": x, "baseline": round(l, 1), "z": round(z, 1)} for z, t, x, l in top],
        }
        # write in the background so reading the firehose never pauses
        write_q.put((minute, counts, flags, status))
        if raw and detector.minutes % config.CLIP_CHECK_EVERY_MIN == 0:
            # live only: save replay clips around trends that have finished unfolding
            asyncio.create_task(asyncio.to_thread(retry, clips.save_pending, db, what="saving clips"))

    # replay finished: wait until every minute is saved, every spike explained and the last
    # minute forecast (and graded), not just until the queues look empty
    for q in (write_q, flag_q, forecast_q):
        await asyncio.to_thread(q.join)
    print("[worker] replay finished")


class Placed:
    """Tracks flags still waiting to be merged or turned into a trend, by minute, so the
    forecaster never forecasts a minute before its trends' words are settled."""
    def __init__(self):
        self.pending, self.cv = {}, threading.Condition()

    def add(self, minute):
        with self.cv:
            self.pending[minute] = self.pending.get(minute, 0) + 1

    def done(self, minute):
        with self.cv:
            self.pending[minute] -= 1
            if not self.pending[minute]:
                del self.pending[minute]
            self.cv.notify_all()

    def wait(self, minute):
        with self.cv:
            self.cv.wait_for(lambda: not any(m <= minute for m in self.pending))


def start_agents(db, placed, may_skip):
    """Embedding, merging and the explainer are slow network calls, so they run in their own
    thread, one flag at a time (so two flags in the same minute can merge correctly)."""
    q = queue.Queue()
    if config.RECORD_ONLY:
        # no AI: spikes are still detected and saved (and graded later by backtest.py), not explained
        def skip():
            while True:
                flag, _, minute = q.get()
                print(f"[agents] record-only: not explaining '{flag['term']}'")
                placed.done(minute)
                q.task_done()
        threading.Thread(target=skip, daemon=True).start()
        fq = queue.Queue()
        def drain():
            while True:
                fq.get()
                fq.task_done()
        threading.Thread(target=drain, daemon=True).start()
        return q, fq
    from embed import Embedder
    from explainer import Explainer
    main = get_db()   # caches live in the main database so every replay can reuse them
    emb, explainer = Embedder(cache=main.emb_cache), Explainer(cache=main.llm_cache)
    store.setup_vectors(db, emb)

    def loop():
        while True:
            try:
                flag, recent, minute = q.get(timeout=300)
            except queue.Empty:   # quiet for 5 min: retry trends the AI couldn't explain earlier
                try:
                    trends.retry_unexplained(db, emb, explainer)
                except Exception as e:
                    print(f"[agents] retry failed: {e!r}")
                continue
            settled = []
            def on_placed():
                if not settled:
                    settled.append(1)
                    placed.done(minute)
            try:
                retry(trends.handle_flag, db, emb, explainer, flag, recent, minute, on_placed,
                      what=f"handling '{flag['term']}'")
            except Exception as e:
                print(f"[agents] failed on '{flag['term']}': {e!r}")
            on_placed()   # also when skipped or failed, so the forecaster never waits forever
            q.task_done()

    threading.Thread(target=loop, daemon=True).start()

    fq = queue.Queue()

    def forecast_loop():
        while True:
            minute, taken = fq.get(), 1
            # if we've fallen behind, jump to the newest minute: each forecast is made "as of" its
            # minute, so skipping only means fewer forecasts, never peeking ahead. Replays only skip
            # after the peak (those forecasts aren't graded), so their grade is the same every run.
            while not fq.empty() and may_skip(minute):
                minute, taken = fq.get(), taken + 1
            placed.wait(minute)
            try:
                # no AI forecast sentences: the website no longer shows them, so the AI allowance goes on stories
                retry(forecast.run_all, db, minute, None, what=f"forecasting {minute:%H:%M}")
            except Exception as e:
                print(f"[forecast] failed at {minute:%H:%M}: {e!r}")
            for _ in range(taken):
                fq.task_done()

    threading.Thread(target=forecast_loop, daemon=True).start()
    return q, fq


def start_writer(db, forecast_q):
    """One thread saves finished minutes to Atlas. If several are waiting (fast replays, or
    after an outage) they go in a single request, since each request costs ~3 s on the free tier."""
    q = queue.Queue()

    def loop():
        while True:
            batch = [q.get()]
            while not q.empty():
                batch.append(q.get())
            span = f"{batch[0][0]:%H:%M}" + (f"-{batch[-1][0]:%H:%M}" if len(batch) > 1 else "")
            try:
                retry(_write_batch, db, batch, what=f"saving {span}")
            except Exception as e:
                print(f"[store] failed to save {span}: {e!r}")
            for minute, *_ in batch:
                forecast_q.put(minute)  # forecast once the minute's counts are stored
            for _ in batch:
                q.task_done()

    threading.Thread(target=loop, daemon=True).start()
    return q


def _write_batch(db, batch):
    # safe to repeat after a failed attempt: clear anything half-written for these minutes first
    minutes = [m for m, *_ in batch]
    db.term_counts.delete_many({"minute": {"$in": minutes}})
    store.write_minutes(db, [(m, counts) for m, counts, _, _ in batch],
                        config.REPLAY_MIN_COUNT_TO_STORE if db.name.endswith("_replay") else None)
    for minute, _, flags, _ in batch:
        for f in flags:
            db.spikes.replace_one({"term": f["term"], "minute": minute}, {**f, "minute": minute}, upsert=True)
    db.status.replace_one({"_id": "worker"}, batch[-1][3], upsert=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--replay", help="feed from a saved data/raw_*.jsonl instead of the live firehose")
    p.add_argument("--speed", type=float, default=30, help="replay speed multiplier (0 = max)")
    asyncio.run(run(p.parse_args()))
