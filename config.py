"""Every setting and threshold lives here."""
import os
from dotenv import load_dotenv

load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI", "")
MONGODB_DB = os.getenv("MONGODB_DB", "peak")
# phone alerts (optional): a Telegram bot token from @BotFather, and the website the alerts link to
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
SITE_URL = os.getenv("PEAK_SITE_URL", "https://peak-blush.vercel.app").rstrip("/")
VOYAGE_API_KEY = os.getenv("VOYAGE_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

JETSTREAM_URLS = [   # Bluesky's public Jetstream servers, tried in turn
    "wss://jetstream2.us-east.bsky.network/subscribe?wantedCollections=app.bsky.feed.post",
    "wss://jetstream1.us-east.bsky.network/subscribe?wantedCollections=app.bsky.feed.post",
    "wss://jetstream1.us-west.bsky.network/subscribe?wantedCollections=app.bsky.feed.post",
    "wss://jetstream2.us-west.bsky.network/subscribe?wantedCollections=app.bsky.feed.post",
]
JETSTREAM_REWIND_US = 5_000_000   # on reconnect, resume 5 s before the last post seen, so a drop loses nothing
LANG = "en"
# record-only mode (./run.sh --record-only): save posts and spot spikes, but make no AI or embedding
# requests at all, e.g. overnight, so Groq's daily allowances are full for the demo
RECORD_ONLY = os.getenv("PEAK_RECORD_ONLY") == "1"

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
# Groq's free tier allows each model only 100 requests a day (checked Dec 2026), so work is spread
# over several, tried in order; a model that says its daily limit is used up is skipped until it resets.
GROQ_EXPLAIN_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]   # titles: best first
GROQ_FORECAST_MODELS = ["openai/gpt-oss-20b", "qwen/qwen3.8-27b", "openai/gpt-oss-120b"]  # short sentences: spare the 120b
RISING_MIN_COUNT = 5            # words shown in the dashboard's "rising" list need at least this per minute
RISING_TOP_N = 8

# --- Replay clips of busy periods ---
CLIP_BEFORE_MIN = 40            # minutes saved before a trend is flagged (covers the 15-min warm-up)
CLIP_AFTER_MIN = 60             # minutes saved after it, so the rise, peak and fade are all in the clip
CLIP_CHECK_EVERY_MIN = 10       # how often the worker looks for finished clips to save

# --- Embeddings, merging and explainer (milestone 4) ---
VOYAGE_MODEL = "voyage-3.5-lite"
VOYAGE_DIM = 1024
LOCAL_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
LOCAL_DIM = 384
# free tier: 3 a minute without a card on file; with a card (still free within the allowance) set
# VOYAGE_CALLS_PER_MIN=300 in .env
VOYAGE_MAX_CALLS_PER_MIN = int(os.getenv("VOYAGE_CALLS_PER_MIN", "3"))
VOYAGE_RERANK_MODEL = "rerank-2.5-lite"
POSTS_PER_TREND = 30            # recent posts embedded for each flagged term
MERGE_SHARE = 0.5               # merge if more than this share of posts point at one live trend
SAMPLE_POSTS = 15               # varied posts sent to the explainer
GROQ_MAX_CALLS_PER_MIN = 20
NSFW_LABELS = {"porn", "sexual", "nudity", "graphic-media", "gore", "nsfl"}
# a new post counts as "same topic" if its score (cosine mapped to 0..1) against a trend's centre is at least this.
# Measured on real posts: 'christmas tree' vs 'christmas' 81% of posts pass; 'trump' 7%, 'bucket' 20% (voyage).
MERGE_MIN_SCORE = {"voyage": 0.80, "local": 0.70}

# --- Forecasting and self-scoring (milestone 5) ---
FIT_PRE_MINUTES = 30            # history before the flag used for the baseline and the fit
# normal level = this percentile of those minutes (50 = median); experiments can override it
BASELINE_PERCENTILE = float(os.getenv("PEAK_BASELINE_PCT", "50"))
FIT_MIN_MINUTES = 8             # need at least this many minutes of data to fit
FIT_MIN_TOTAL = 30              # ...and at least this many extra posts above normal
FIT_MAX_AHEAD_MIN = 240         # peak can't be predicted further ahead than this
BOOTSTRAP_N = 100               # refits used for the 90% range
FORECAST_SENTENCE_EVERY_MIN = 5 # how often the AI rewrites each trend's forecast sentence
PEAKING_WINDOW_MIN = 2          # within this many minutes of the predicted peak = "Peaking"
RESOLVE_FRACTION = 0.4          # resolved when the rate stays below 40% of its max...
RESOLVE_QUIET_MIN = 10          # ...for 10 minutes after the max
TREND_MAX_AGE_H = 6             # give up on trends that never resolve
# Every 90% peak range is at least this many minutes either side. Learned from 356 forecasts on
# 20 simulated bursty trends: +/-22 min made the range catch the real peak ~89-94% of the time.
MIN_RANGE_HALF_MIN = 22

# replay: race through the quiet part, then slow to normal replay speed this many minutes before the first spike
FASTFORWARD_LEAD_MIN = 1   # minutes of normal speed before the trend's word first shows in Rising
RISING_LEAD_MAX_MIN = 15   # look this far back before the flag for that first appearance
REPLAY_AFTER_PEAK_MIN = 18  # keep normal replay speed until this long after the busiest minute, so the fade
                           # plays at the same speed as the rise (it's graded ~10-16 min after the peak)
REPLAY_TURBO_SPEED = 180   # then race through the rest of the file
REPLAY_MIN_COUNT_TO_STORE = 5   # replays save fewer rare words so the free cluster keeps up

TELEGRAM_SENDS_PER_SEC = 25     # Telegram allows about 30 messages a second; a little under, to be safe
LEASE_SECONDS = 90              # a crashed Peak's claim on the bot runs out after this long
