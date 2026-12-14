"""The Peak worker: ingest -> count -> (later: detect, agents, forecast, score)."""
import argparse
import asyncio
import time
from db import get_db
from counter import MinuteCounter
from rawlog import RawLog
import jetstream
import store


async def run(args):
    db = get_db()
    store.setup(db)
    counter, raw = MinuteCounter(), RawLog()
    started = time.time()
    print("[worker] running; a summary prints every minute (Ctrl+C to stop)")

    async for _, post in jetstream.stream():
        raw.write(post)
        closed = counter.add(post)
        if not closed:
            continue
        raw.flush()
        lag = time.time() - post["time_us"] / 1e6
        # write in the background so reading the firehose never pauses
        asyncio.create_task(flush(db, closed, lag, started))


async def flush(db, closed, lag, started):
    minute, counts, n_posts = closed
    t0 = time.time()
    stored = await asyncio.to_thread(store.write_minute, db, minute, counts)
    top = ", ".join(f"{t}={c}" for t, c in counts.most_common(6))
    print(f"[{minute:%H:%M}] {n_posts} posts ({n_posts/60:.1f}/s), {len(counts)} terms, "
          f"{stored} stored in {time.time()-t0:.2f}s, lag {lag:.1f}s, uptime {(time.time()-started)/60:.0f}m")
    print(f"         top: {top}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    asyncio.run(run(p.parse_args()))
