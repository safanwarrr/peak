"""Milestone 1 check: ping Atlas, then print live English posts and the rate."""
import asyncio
import time
import jetstream


def check_atlas():
    try:
        from db import get_db
        db = get_db()
        print(f"[atlas] connected OK, database '{db.name}'")
    except SystemExit as e:
        print(f"[atlas] skipped: {e}")
    except Exception as e:
        print(f"[atlas] FAILED: {e!r}")


async def main(seconds=20):
    start, n = time.time(), 0
    async for _, post in jetstream.stream():
        n += 1
        if n <= 15:
            print(f"  {post['text'][:100]!r}")
        if time.time() - start > seconds:
            break
    print(f"[jetstream] {n} English posts in {seconds}s = {n/seconds:.1f} posts/sec")


if __name__ == "__main__":
    check_atlas()
    asyncio.run(main())
