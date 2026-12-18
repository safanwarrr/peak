"""Reads the Bluesky firehose and yields clean English posts."""
import asyncio
import json
from collections import deque
import websockets
import config

# news outlets' accounts (filled in by worker.py): kept even without an 'en' tag, since outlets rarely set one
KEEP_DIDS = set()


def parse(raw: str):
    """Turn one raw Jetstream message into a post dict, or None if we don't want it."""
    return parse_msg(json.loads(raw))


def parse_msg(msg):
    if msg.get("kind") != "commit":
        return None
    c = msg.get("commit", {})
    if c.get("operation") != "create":
        return None
    rec = c.get("record", {})
    lang_ok = config.LANG in (rec.get("langs") or [])
    if not lang_ok and msg.get("did") not in KEEP_DIDS:
        return None
    text = rec.get("text", "")
    if not text:
        return None
    labels = [v.get("val") for v in (rec.get("labels") or {}).get("values", [])]
    embed = rec.get("embed") or {}
    link = (embed.get("external") or (embed.get("media") or {}).get("external") or {}).get("title", "")
    post = {
        "uri": f"at://{msg['did']}/{c.get('collection')}/{c.get('rkey')}",
        "did": msg["did"],
        "text": text,
        "created_at": rec.get("createdAt"),
        "time_us": msg.get("time_us"),
        "labels": labels,
    }
    if link:
        post["link"] = link       # the headline of a shared article
    if not lang_ok:
        post["lang_ok"] = False   # an outlet post without a language tag: recorded, but not counted for trends
    return post


async def stream():
    """Yield (raw, post) forever, trying each server in turn and reconnecting on failure with growing waits.
    After a drop it asks the server to resume from just before the last post seen (Jetstream's cursor), so the
    posts written during the gap still arrive (posts already passed on are skipped)."""
    backoff, last_us = 1, None
    recent, seen = deque(maxlen=5000), set()   # posts already passed on, so the rewound seconds aren't repeated
    while True:
        for url in config.JETSTREAM_URLS:
            full = f"{url}&cursor={last_us - config.JETSTREAM_REWIND_US}" if last_us else url
            try:
                async with websockets.connect(full, open_timeout=10, max_size=None, ping_interval=20) as ws:
                    print(f"[jetstream] connected: {url.split('?')[0]}" + (" (resuming where it left off)" if last_us else ""))
                    backoff = 1
                    async for raw in ws:
                        msg = json.loads(raw)
                        last_us = msg.get("time_us") or last_us
                        post = parse_msg(msg)
                        if post and post["uri"] not in seen:
                            if len(recent) == recent.maxlen:
                                seen.discard(recent[0])
                            recent.append(post["uri"]); seen.add(post["uri"])
                            yield raw, post
            except Exception as e:
                print(f"[jetstream] {url.split('?')[0]} failed: {e!r}")
        await asyncio.sleep(backoff)
        backoff = min(backoff * 2, 30)
