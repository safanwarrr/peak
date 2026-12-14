"""Every setting and threshold lives here."""
import os
from dotenv import load_dotenv

load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI", "")
MONGODB_DB = os.getenv("MONGODB_DB", "peak")
VOYAGE_API_KEY = os.getenv("VOYAGE_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

JETSTREAM_URLS = [
    "wss://jetstream2.us-east.bsky.network/subscribe?wantedCollections=app.bsky.feed.post",
    "wss://jetstream.us-east.bsky.network/xrpc/network.bsky.jetstream.subscribeEvents"
    "?collections=app.bsky.feed.post&kinds=commit",
]
LANG = "en"

# --- Counting (milestone 2) ---
MIN_COUNT_TO_STORE = 3          # only store terms seen >= this many times in a minute
TERM_COUNTS_TTL_S = 6 * 3600    # term_counts docs expire after 6h (keeps us inside 512 MB)
POST_BUFFER_MINUTES = 30        # recent posts kept in RAM for later trend lookups
DATA_DIR = "data"
