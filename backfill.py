"""Download real Bluesky posts from the past (Jetstream keeps about a day) into a raw file,
the same format the live worker saves, so missed hours can be graded and replayed.
    python backfill.py 2026-12-15T05:10 2026-12-15T15:26     (local time)
Writes data/backfill_<start>_<end>.jsonl."""
import asyncio
import json
import sys
import time
from datetime import datetime

import websockets

import config
import jetstream


async def fetch(start, end, out):
    cursor, n, last_print = int(start.timestamp() * 1e6), 0, time.time()
    end_us = int(end.timestamp() * 1e6)
    while cursor < end_us:
        url = f"{config.JETSTREAM_URLS[0]}&cursor={cursor}"
        try:
            async with websockets.connect(url, max_size=None, open_timeout=15) as ws:
                async for raw in ws:
                    t = json.loads(raw).get("time_us", 0)
                    if t >= end_us:
                        return n
                    cursor = max(cursor, t)
                    post = jetstream.parse(raw)
                    if post:
                        out.write(json.dumps(post) + "\n")
                        n += 1
                    if time.time() - last_print > 10:
                        last_print = time.time()
                        print(f"  at {datetime.fromtimestamp(t / 1e6):%H:%M}, {n} English posts", flush=True)
        except Exception as e:
            print(f"  reconnecting from {datetime.fromtimestamp(cursor / 1e6):%H:%M} ({e!r})", flush=True)
            await asyncio.sleep(2)
    return n


if __name__ == "__main__":
    start, end = datetime.fromisoformat(sys.argv[1]), datetime.fromisoformat(sys.argv[2])
    path = f"{config.DATA_DIR}/backfill_{start:%Y%m%d_%H%M}_{end:%H%M}.jsonl"
    with open(path, "w") as f:
        n = asyncio.run(fetch(start, end, f))
    print(f"saved {n} posts to {path}")
