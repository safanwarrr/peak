"""Creates the collections we need and writes to them."""
from pymongo.errors import CollectionInvalid
import config


def setup(db):
    """Create the time-series collection once; safe to call every start."""
    try:
        db.create_collection(
            "term_counts",
            timeseries={"timeField": "minute", "metaField": "term", "granularity": "minutes"},
            expireAfterSeconds=config.TERM_COUNTS_TTL_S,
        )
        print("[store] created time-series collection term_counts")
    except CollectionInvalid:
        pass  # already exists
    db.term_counts.create_index([("term", 1), ("minute", 1)])


def write_minute(db, minute, counts: dict) -> int:
    """Store every term with count >= MIN_COUNT_TO_STORE for this minute. Returns how many."""
    docs = [{"minute": minute, "term": t, "count": c}
            for t, c in counts.items() if c >= config.MIN_COUNT_TO_STORE]
    if docs:
        db.term_counts.insert_many(docs, ordered=False)
    return len(docs)
