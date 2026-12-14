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


class Explainer:
    def __init__(self, cache=None):
        from groq import Groq
        self.client = Groq(api_key=config.GROQ_API_KEY, max_retries=0)
        self.cache = {}
        self.store = cache   # optional MongoDB collection: explanations survive restarts and replays
        self._calls, self._lock = [], threading.Lock()

    def _wait_for_slot(self):
        with self._lock:
            now = time.time()
            self._calls = [t for t in self._calls if now - t < 60]
            if len(self._calls) >= config.GROQ_MAX_CALLS_PER_MIN:
                time.sleep(60 - (now - self._calls[0]) + 0.5)
            self._calls.append(time.time())

    def _ask(self, messages):
        delay = 2
        for attempt in range(6):
            model = config.GROQ_MODEL if attempt < 4 else config.GROQ_FALLBACK_MODEL
            try:
                self._wait_for_slot()
                r = self.client.chat.completions.create(
                    model=model, messages=messages, temperature=0.2,
                    response_format={"type": "json_object"}, reasoning_effort="low")
                return json.loads(r.choices[0].message.content)
            except Exception as e:
                status = getattr(e, "status_code", None)
                print(f"[explainer] attempt {attempt + 1} failed ({status or type(e).__name__}); retrying in {delay}s")
                time.sleep(delay)
                delay = min(delay * 2, 60)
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
    "Times are HH:MM. Round post counts (e.g. ~4k). At most 22 words, plain English, no hype. "
    'Reply as JSON: {"sentence": "..."}. Example: {"sentence": "Likely to peak around 16:40 (16:25-17:00), ~4k more posts."}'
)


def _forecast_sentence(self, title, now, fit, status):
    more = max(fit["K"] - fit["so_far"], 0)
    tense = "in the past" if fit["t0_at"] <= now else "still ahead"
    facts = (f"Trend: {title}\nNow: {now:%H:%M}\nStatus: {status} (the predicted peak is {tense})\n"
             f"Predicted peak: {fit['t0_at']:%H:%M} (90% range {fit['t0_lo_at']:%H:%M}-{fit['t0_hi_at']:%H:%M})\n"
             f"Extra posts so far: {fit['so_far']:.0f}; predicted extra posts still to come: {more:.0f} "
             f"(range {max(fit['K_lo'] - fit['so_far'], 0):.0f}-{max(fit['K_hi'] - fit['so_far'], 0):.0f})")
    out = self._ask([{"role": "system", "content": FORECAST_SYSTEM}, {"role": "user", "content": facts}])
    s = out.get("sentence") if isinstance(out, dict) else None
    return str(s)[:200] if s else None


Explainer.forecast_sentence = _forecast_sentence
