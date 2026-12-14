"""Reads the Bluesky firehose and yields clean English posts."""
import asyncio
import json
import websockets
import config


def parse(raw: str):
    """Turn one raw Jetstream message into a post dict, or None if we don't want it."""
    msg = json.loads(raw)
    if msg.get("kind") != "commit":
        return None
    c = msg.get("commit", {})
    if c.get("operation") != "create":
        return None
    rec = c.get("record", {})
    if config.LANG not in (rec.get("langs") or []):
        return None
    text = rec.get("text", "")
    if not text:
        return None
    labels = [v.get("val") for v in (rec.get("labels") or {}).get("values", [])]
    return {
        "uri": f"at://{msg['did']}/{c.get('collection')}/{c.get('rkey')}",
        "did": msg["did"],
        "text": text,
        "created_at": rec.get("createdAt"),
        "time_us": msg.get("time_us"),
        "labels": labels,
    }


async def stream():
    """Yield (raw, post) forever, trying each endpoint and reconnecting on failure."""
    backoff = 1
    while True:
        for url in config.JETSTREAM_URLS:
            try:
                async with websockets.connect(url, open_timeout=10, max_size=None, ping_interval=20) as ws:
                    print(f"[jetstream] connected: {url.split('?')[0]}")
                    backoff = 1
                    async for raw in ws:
                        post = parse(raw)
                        if post:
                            yield raw, post
            except Exception as e:
                print(f"[jetstream] {url.split('?')[0]} failed: {e!r}")
        await asyncio.sleep(backoff)
        backoff = min(backoff * 2, 30)
