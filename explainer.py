"""Explainer agent: asks the LLM for a title, a one-line explanation, a category and a
'safe to show on stage' verdict. Rate-limited, retried on 429 errors, and cached."""
import json
import threading
import time
import config

CATEGORIES = ["news", "politics", "sports", "entertainment", "music", "tech", "gaming",
              "science", "weather", "meme", "other"]

SYSTEM = (
    "You label social media trends for a live dashboard shown on a big screen to a professional audience. "
    "You are given the words that suddenly spiked on Bluesky and a sample of posts using them. "
    "Reply with a JSON object only, with exactly these keys:\n"
    '  "title": 2-6 words naming the trend,\n'
    '  "one_line": at most 20 plain words saying what people are talking about and why, based only on the posts,\n'
    f'  "category": one of {CATEGORIES},\n'
    '  "safe_for_demo": judge the trend as a whole, not stray posts. News, politics, sport, holidays and everyday '
    "chat are fine (true). Use false only if the trend itself is mainly sexual, hateful, graphically violent, "
    "harassment of a private person, or spam.\n"
    "Do not invent facts that are not in the posts. If the posts are too mixed to tell, say so in one_line. "
    "Never mention adult or offensive content in title or one_line; describe only the main topic."
)


def _retry_after(msg):
    """Seconds from Groq's 'Please try again in 14m24s' (default 10 min if it doesn't say)."""
    import re
    m = re.search(r"try again in ((\d+)h)?((\d+)m(?!s))?(([\d.]+)(ms|s))?", msg)
    if not m or not any(m.groups()):
        return 600
    sec = float(m.group(6) or 0) / (1000 if m.group(7) == "ms" else 1)
    return int(m.group(2) or 0) * 3600 + int(m.group(4) or 0) * 60 + sec


class Explainer:
    def __init__(self, cache=None):
        from groq import Groq
        self.client = Groq(api_key=config.GROQ_API_KEY, max_retries=0)
        self.cache = {}
        self.store = cache   # optional MongoDB collection: explanations survive restarts and replays
        self._calls, self._lock = [], threading.Lock()
        self.spent = {}      # model -> time its daily allowance comes back

    def _wait_for_slot(self):
        with self._lock:
            now = time.time()
            self._calls = [t for t in self._calls if now - t < 60]
            if len(self._calls) >= config.GROQ_MAX_CALLS_PER_MIN:
                time.sleep(60 - (now - self._calls[0]) + 0.5)
            self._calls.append(time.time())

    def _ask(self, messages, models=None):
        """Try each model in order. A model out of daily requests is skipped (until it resets) at
        once instead of retried; a refused key stops at once; other errors (busy minute, network) get a few
        quick retries."""
        for model in models or config.GROQ_EXPLAIN_MODELS:
            if self.spent.get(model, 0) > time.time():
                continue
            delay = 2
            for attempt in range(3):
                try:
                    self._wait_for_slot()
                    extra = {"reasoning_effort": "low"} if model.startswith("openai/gpt-oss") else {}
                    r = self.client.chat.completions.create(
                        model=model, messages=messages, temperature=0.2,
                        response_format={"type": "json_object"}, **extra)
                    print(f"[explainer] asked {model}")   # one of its ~100 free requests a day
                    return json.loads(r.choices[0].message.content)
                except Exception as e:
                    msg = str(e)
                    if getattr(e, "status_code", None) == 429 and ("per day" in msg or "(RPD)" in msg or "(TPD)" in msg):
                        self.spent[model] = time.time() + _retry_after(msg)
                        print(f"[explainer] {model} is out of free requests for today; trying the next model")
                        break
                    if getattr(e, "status_code", None) in (401, 403):
                        # the key itself was refused: every model uses the same key, so retrying is pointless.
                        # Stories wait as "AI unavailable" and are retried later (retry_unexplained).
                        print(f"[explainer] Groq refused the key ({e.status_code}): check GROQ_API_KEY in .env")
                        return None
                    print(f"[explainer] {model} attempt {attempt + 1} failed ({getattr(e, 'status_code', None) or type(e).__name__}); retrying in {delay}s")
                    time.sleep(delay)
                    delay *= 2
        return None

    def explain(self, terms, posts):
        key = tuple(sorted(terms))
        if key in self.cache:
            return self.cache[key]
        if self.store is not None:
            hit = self.store.find_one({"_id": "|".join(key)})
            if hit:
                self.cache[key] = hit["result"]
                return hit["result"]
        sample = "\n".join(f"{i + 1}. {p['text'][:280].replace(chr(10), ' ')}" for i, p in enumerate(posts))
        out = self._ask([{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": f"Spiking words: {', '.join(terms)}\n\nPosts:\n{sample}"}])
        if out is None:   # no model answered (free allowance used up, or network): try again later
            return {"title": None, "one_line": None, "category": "other", "safe_for_demo": False,
                    "error": "AI unavailable"}
        result = self._validate(out)
        self.cache[key] = result
        if self.store is not None and not result.get("error"):
            self.store.replace_one({"_id": "|".join(key)}, {"result": result}, upsert=True)
        return result

    @staticmethod
    def _validate(out):
        """Anything malformed is hidden rather than shown: safest for a live room."""
        if not isinstance(out, dict) or not all(k in out for k in ("title", "one_line", "category", "safe_for_demo")):
            return {"title": None, "one_line": None, "category": "other", "safe_for_demo": False,
                    "error": "bad or missing LLM reply"}
        return {"title": str(out["title"])[:60], "one_line": str(out["one_line"])[:200],
                "category": out["category"] if out["category"] in CATEGORIES else "other",
                "safe_for_demo": out["safe_for_demo"] is True}


FORECAST_SYSTEM = (
    "You write one short forecast sentence for a live trends dashboard. Use only the numbers given. "
    "Times are HH:MM. Quote the posts-still-to-come number, rounded (e.g. ~4k); never invent other counts. At most 22 words, plain English, no hype. "
    'Reply as JSON: {"sentence": "..."}. Example: {"sentence": "Likely to peak around 16:40 (16:25-17:00), ~4k more posts."}'
)


def _forecast_sentence(self, title, now, fit, status):
    more = max(fit["K"] - fit["so_far"], 0)
    tense = "in the past" if fit["t0_at"] <= now else "still ahead"
    facts = (f"Trend: {title}\nNow: {now:%H:%M}\nStatus: {status} (the predicted peak is {tense})\n"
             f"Predicted peak: {fit['t0_at']:%H:%M} (90% range {fit['t0_lo_at']:%H:%M}-{fit['t0_hi_at']:%H:%M})\n"
             f"Posts so far: {fit['so_far']:.0f}; posts still to come: {more:.0f}")
    # saved by its exact numbers, so a replay (which repeats them exactly) never asks again. The title is
    # left out of the key: when a merge renames the trend depends on network timing, not on the data.
    import hashlib
    key = "forecast|" + hashlib.sha1(facts.split("\n", 1)[1].encode()).hexdigest()
    if self.store is not None:
        hit = self.store.find_one({"_id": key})
        if hit:
            return hit["result"]
    out = self._ask([{"role": "system", "content": FORECAST_SYSTEM}, {"role": "user", "content": facts}],
                    config.GROQ_FORECAST_MODELS)
    s = out.get("sentence") if isinstance(out, dict) else None
    s = str(s)[:200] if s else None
    if s and self.store is not None:
        self.store.replace_one({"_id": key}, {"result": s}, upsert=True)
    return s


Explainer.forecast_sentence = _forecast_sentence
