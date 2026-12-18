"""B7/B8: the Bluesky feed. (1) The first server is dead: Peak must move to the next. (2) The connection drops
mid-stream: Peak must reconnect and resume, with no gap and no repeated posts. Reads the real feed for ~1 min."""
import asyncio, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config, jetstream, websockets
config.JETSTREAM_URLS = ["wss://dead.invalid/subscribe?wantedCollections=app.bsky.feed.post"] + config.JETSTREAM_URLS
real_connect = websockets.connect
DROP = {"armed": False}
class Dropping:
    """Wraps the websocket and cuts it after 15 s, as if the Wi-Fi went off."""
    def __init__(self, cm): self.cm = cm
    async def __aenter__(self):
        self.ws = await self.cm.__aenter__(); self.t = time.time(); return self
    async def __aexit__(self, *a): return await self.cm.__aexit__(*a)
    def __aiter__(self): return self
    async def __anext__(self):
        if DROP["armed"] and time.time() - self.t > 15:
            DROP["armed"] = False; print(">>> CONNECTION CUT", flush=True)
            raise ConnectionResetError("simulated network drop")
        return await self.ws.recv()
def connect(url, **k):
    print(">>> connecting to", url.split("?")[0], "cursor" if "cursor=" in url else "", flush=True)
    return Dropping(real_connect(url, **k))
jetstream.websockets.connect = connect
async def main():
    DROP["armed"] = True
    times, uris, gap_at = [], [], None
    t0 = time.time()
    async for raw, post in jetstream.stream():
        times.append(post["time_us"]); uris.append(post["uri"])
        if time.time() - t0 > 45: break
    dup = len(uris) - len(set(uris))
    ts = sorted(times); biggest = max((b - a) for a, b in zip(ts, ts[1:])) / 1e6
    print(f">>> {len(uris)} posts in 45 s, {dup} repeated, biggest gap between posts {biggest:.1f}s")
asyncio.run(main())
