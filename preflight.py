"""Quick checks before starting: is each online service reachable? Prints one line each."""
import asyncio
import sys
import config


def check(name, fn, required):
    try:
        detail = fn()
        print(f"  OK    {name}{(': ' + detail) if detail else ''}")
        return True
    except Exception as e:
        print(f"  {'FAIL' if required else 'WARN'}  {name}: {str(e)[:120]}")
        return not required


def atlas():
    from db import get_db
    get_db()
    return ""


def voyage():
    if not config.VOYAGE_API_KEY:
        raise RuntimeError("no VOYAGE_API_KEY; the local embedding model will be used")
    import voyageai
    try:
        voyageai.Client(api_key=config.VOYAGE_API_KEY, max_retries=0).embed(["ok"], model=config.VOYAGE_MODEL)
    except Exception as e:
        if "RateLimit" in type(e).__name__:
            return "key works (busy: free tier allows 3 requests a minute)"
        raise
    return ""


def groq():
    from groq import Groq
    Groq(api_key=config.GROQ_API_KEY, max_retries=0).models.list()
    return ""


def telegram():
    import alerts
    me = alerts.call("getMe")
    if not me:
        raise RuntimeError("the bot key in .env (TELEGRAM_BOT_TOKEN) was refused: phone alerts would be off")
    return f"@{me['username']}"


def jetstream():
    import websockets

    async def one():
        async with websockets.connect(config.JETSTREAM_URLS[0], open_timeout=8) as ws:
            await asyncio.wait_for(ws.recv(), 8)
    asyncio.run(one())
    return ""


if __name__ == "__main__":
    replay = "--replay" in sys.argv
    print("Preflight checks:")
    ok = check("MongoDB Atlas", atlas, True)
    ok &= check("Groq (AI explanations)", groq, True)
    if not replay:   # replays reuse saved embeddings, so don't spend one of Voyage's 3 requests a minute
        ok &= check("Voyage AI (embeddings)", voyage, False)
    if not replay:
        ok &= check("Bluesky Jetstream", jetstream, True)
    if config.TELEGRAM_BOT_TOKEN and not config.RECORD_ONLY:   # a key that's set but broken would silently stop alerts
        ok &= check("Telegram (phone alerts)", telegram, True)
    if not ok:
        print("\nSomething required is unreachable. On venue wifi, try your phone's hotspot."
              + ("" if replay else " If only Bluesky is down, use: ./run.sh --replay <file>"))
        sys.exit(1)
