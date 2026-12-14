"""The Peak worker: ingest -> count -> detect -> (later: agents, forecast, score)."""
import argparse
import asyncio
import json
import queue
import threading
import time
from datetime import datetime, timezone
from db import get_db, retry
from counter import MinuteCounter
from detector import SpikeDetector
from rawlog import RawLog
import clips
import forecast
import config
import jetstream
import store
import trends


async def replay(path, speed):
    """Feed posts from a saved jsonl file, keeping their original spacing divided by `speed`
    (speed 0 = as fast as possible)."""
    prev = None
    with open(path) as f:
        for line in f:
            post = json.loads(line)
            if prev is not None and speed > 0:
                gap = (post["time_us"] - prev) / 1e6 / speed
                if gap > 0.001:
                    await asyncio.sleep(min(gap, 5))
            prev = post["time_us"]
            yield None, post


async def run(args):
    # replays go to a separate database so they never mix with live data
    db = get_db(config.MONGODB_DB + '_replay' if args.replay else None)
    store.setup(db)
    if args.replay:
        store.reset_replay(db)
    counter, detector = MinuteCounter(), SpikeDetector()
    flag_q, forecast_q = start_agents(db)
    raw = None if args.replay else RawLog()
    source = replay(args.replay, args.speed) if args.replay else jetstream.stream()
    started = time.time()
    print(f"[worker] {'replaying ' + args.replay if args.replay else 'live'}; "
          f"warming up for {config.WARMUP_MINUTES} min")

    async for _, post in source:
        if raw:
            raw.write(post)
        closed = counter.add(post)
        if not closed:
            continue
        if raw:
            raw.flush()
        minute, counts, n_posts = closed
        lag = time.time() - post["time_us"] / 1e6
        flags, top = detector.update(counts)

        print(f"[{minute:%H:%M}] {n_posts} posts ({n_posts/60:.1f}/s), {len(counts)} terms, "
              f"{len(detector.lam)} baselines, lag {lag:.1f}s"
              + (f", WARMING UP ({config.WARMUP_MINUTES - detector.minutes} min left)" if detector.warming_up else ""))
        print("         top z: " + ", ".join(f"{t}={x} (base {l:.1f}, z {z:.1f})" for z, t, x, l in top[:3]))
        for f in flags:
            print(f"  >>> SPIKE: '{f['term']}' {f['count']}/min vs baseline {f['baseline']} (z={f['z']})")
            flag_q.put((f, list(counter.recent), minute))  # handled one at a time in the agent thread

        status = {
            "updated_at": datetime.now(timezone.utc), "started_at": datetime.fromtimestamp(started, timezone.utc),
            "minute": minute, "posts_per_sec": round(n_posts / 60, 1), "warming_up": detector.warming_up,
            "warmup_left_min": max(0, config.WARMUP_MINUTES - detector.minutes),
            "flagged": sorted(detector.flagged), "replay": bool(args.replay), "baselines": len(detector.lam),
            "rising": [{"term": t, "count": x, "baseline": round(l, 1), "z": round(z, 1)} for z, t, x, l in top],
        }
        # write in the background so reading the firehose never pauses
        asyncio.create_task(asyncio.to_thread(write_minute, db, minute, counts, flags, status, forecast_q))
        if raw and detector.minutes % config.CLIP_CHECK_EVERY_MIN == 0:
            # live only: save replay clips around trends that have finished unfolding
            asyncio.create_task(asyncio.to_thread(retry, clips.save_pending, db, what="saving clips"))

    await asyncio.sleep(3)  # let the last background writes finish (replay mode)
    while not (flag_q.empty() and forecast_q.empty()):  # and the last trends get explained and forecast
        await asyncio.sleep(2)


def start_agents(db):
    """Embedding, merging and the explainer are slow network calls, so they run in their own
    thread, one flag at a time (so two flags in the same minute can merge correctly)."""
    from embed import Embedder
    from explainer import Explainer
    emb, explainer = Embedder(), Explainer(cache=get_db().llm_cache)
    store.setup_vectors(db, emb)
    q = queue.Queue()

    def loop():
        while True:
            flag, recent, minute = q.get()
            try:
                retry(trends.handle_flag, db, emb, explainer, flag, recent, minute, what=f"handling '{flag['term']}'")
            except Exception as e:
                print(f"[agents] failed on '{flag['term']}': {e!r}")

    threading.Thread(target=loop, daemon=True).start()

    fq = queue.Queue()

    def forecast_loop():
        while True:
            minute = fq.get()
            try:
                retry(forecast.run_all, db, minute, explainer, what=f"forecasting {minute:%H:%M}")
            except Exception as e:
                print(f"[forecast] failed at {minute:%H:%M}: {e!r}")

    threading.Thread(target=forecast_loop, daemon=True).start()
    return q, fq


def write_minute(db, minute, counts, flags, status, forecast_q):
    retry(_write_minute, db, minute, counts, flags, status, what=f"saving minute {minute:%H:%M}")
    forecast_q.put(minute)  # forecast once this minute's counts are stored


def _write_minute(db, minute, counts, flags, status):
    # safe to repeat after a failed attempt: clear anything half-written for this minute first
    db.term_counts.delete_many({"minute": minute})
    store.write_minute(db, minute, counts)
    for f in flags:
        db.spikes.replace_one({"term": f["term"], "minute": minute}, {**f, "minute": minute}, upsert=True)
    db.status.replace_one({"_id": "worker"}, status, upsert=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--replay", help="feed from a saved data/raw_*.jsonl instead of the live firehose")
    p.add_argument("--speed", type=float, default=10, help="replay speed multiplier (0 = max)")
    asyncio.run(run(p.parse_args()))
