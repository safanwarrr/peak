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

# --- Spike detection (milestone 3) ---
ONE_PER_AUTHOR = True           # each author counts at most once per term per minute
EWMA_ALPHA = 0.023              # baseline update weight; ~30-minute half-life
WARMUP_MINUTES = 15             # no flags until this many minutes of data
SPIKE_MIN_COUNT = 15            # needs at least this many per minute...
SPIKE_Z = 6.0                   # ...and z = (x - lambda) / sqrt(lambda + 1) at least this...
SPIKE_STREAK = 2                # ...for this many minutes in a row
BASELINE_PRUNE = 0.02           # forget terms whose baseline drops below this

# --- LLM agents (milestone 4) ---
GROQ_MODEL = "openai/gpt-oss-120b"        # llama-3.3-70b-versatile is no longer on Groq
GROQ_FALLBACK_MODEL = "openai/gpt-oss-20b"
RISING_MIN_COUNT = 5            # words shown in the dashboard's "rising" list need at least this per minute
RISING_TOP_N = 8

# --- Replay clips of busy periods ---
CLIP_BEFORE_MIN = 40            # minutes saved before a trend is flagged (covers the 15-min warm-up)
CLIP_AFTER_MIN = 60             # minutes saved after it, so the rise, peak and fade are all in the clip
CLIP_CHECK_EVERY_MIN = 10       # how often the worker looks for finished clips to save
