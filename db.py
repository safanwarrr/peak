"""MongoDB connection helper."""
from pymongo import MongoClient
import config


def get_db(name=None):
    if not config.MONGODB_URI or "USER:PASSWORD" in config.MONGODB_URI:
        raise SystemExit("MONGODB_URI is missing: copy .env.example to .env and fill it in.")
    client = MongoClient(config.MONGODB_URI, serverSelectionTimeoutMS=8000, tz_aware=True)
    client.admin.command("ping")
    return client[name or config.MONGODB_DB]


def retry(fn, *args, what="database write", max_wait_s=600, **kwargs):
    """Run fn, and if Atlas is briefly unreachable (e.g. the free cluster switching its main
    server, which can take a few minutes), wait and try again instead of losing the data."""
    import time
    from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError, NetworkTimeout, AutoReconnect
    delay, waited = 2, 0
    while True:
        try:
            return fn(*args, **kwargs)
        except (ConnectionFailure, ServerSelectionTimeoutError, NetworkTimeout, AutoReconnect) as e:
            if waited >= max_wait_s:
                raise
            print(f"[db] {what} failed ({type(e).__name__}); Atlas unreachable, retrying in {delay}s")
            time.sleep(delay)
            waited += delay
            delay = min(delay * 2, 30)
