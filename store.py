"""Creates the collections we need and writes to them."""
from pymongo.errors import CollectionInvalid
import config


def setup(db, expire=True):
    """Create the time-series collection once; safe to call every start. Replays use
    expire=False: a clip recorded days ago would otherwise be deleted as it's replayed."""
    try:
        db.create_collection(
            "term_counts",
            timeseries={"timeField": "minute", "metaField": "term", "granularity": "minutes"},
            **({"expireAfterSeconds": config.TERM_COUNTS_TTL_S} if expire else {}),
        )
        print("[store] created time-series collection term_counts")
    except CollectionInvalid:
        pass  # already exists
    db.term_counts.create_index([("term", 1), ("minute", 1)])


def write_minute(db, minute, counts: dict) -> int:
    """Store every term with count >= MIN_COUNT_TO_STORE for this minute. Returns how many."""
    return write_minutes(db, [(minute, counts)])


def write_minutes(db, batch, min_count=None) -> int:
    """Store several minutes in one request (the free cluster is slow per request)."""
    min_count = min_count or config.MIN_COUNT_TO_STORE
    docs = [{"minute": m, "term": t, "count": c}
            for m, counts in batch for t, c in counts.items() if c >= min_count]
    if docs:
        db.term_counts.insert_many(docs, ordered=False)
    return len(docs)


def setup_vectors(db, embedder, wait=True):
    """Create the trend_posts vector index for the active embedding model (in code, not the UI)
    and wait until Atlas says it is ready to query."""
    import time
    from pymongo.operations import SearchIndexModel
    if "trend_posts" not in db.list_collection_names():
        db.create_collection("trend_posts")
    name = f"vec_{embedder.provider}"
    existing = {i["name"]: i for i in db.trend_posts.list_search_indexes()}
    if name not in existing:
        db.trend_posts.create_search_index(SearchIndexModel(
            name=name, type="vectorSearch",
            definition={"fields": [
                {"type": "vector", "path": embedder.field, "numDimensions": embedder.dim, "similarity": "cosine"},
                {"type": "filter", "path": "trend_id"},
            ]}))
        print(f"[store] creating vector index {name} ({embedder.dim} dims)…")
    while wait:
        idx = {i["name"]: i for i in db.trend_posts.list_search_indexes()}.get(name, {})
        if idx.get("queryable"):
            break
        time.sleep(3)
    db.trend_posts.create_index("trend_id")
    db.trends.create_index("status")
    return name


def reset_replay(db):
    """Empty the replay database before a replay, keeping its indexes (the vector index is slow to rebuild)."""
    db.term_counts.drop()   # recreated without auto-expiry by setup(db, expire=False)
    for name in ("trends", "trend_posts", "forecasts", "spikes", "status", "clips", "scoreboard", "scoreboard_trends", "outlet_posts"):
        if name in db.list_collection_names():
            db[name].delete_many({})
