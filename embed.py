"""Turns text into vectors (lists of numbers that capture meaning).
Uses Voyage AI if a key works; otherwise falls back to a local model, automatically."""
from pymongo.errors import BulkWriteError
import threading
import time
import config


class Embedder:
    def __init__(self, cache=None):
        self.provider, self.dim, self._local, self._voyage = None, None, None, None
        self.cache = cache   # optional MongoDB collection: replays reuse vectors instead of calling Voyage again
        self._calls, self._lock = [], threading.Lock()
        if config.VOYAGE_API_KEY:
            try:
                import voyageai
                self._voyage = voyageai.Client(api_key=config.VOYAGE_API_KEY, max_retries=2)
                self.provider, self.dim = "voyage", config.VOYAGE_DIM
            except Exception as e:
                if "RateLimit" in type(e).__name__ or "429" in str(e):
                    # the key works, we're just over the free per-minute limit: keep Voyage, calls will wait
                    self.provider, self.dim = "voyage", config.VOYAGE_DIM
                else:
                    print(f"[embed] Voyage unavailable ({e!r}); using local model")
        if not self.provider:
            self._use_local()
        print(f"[embed] using {self.provider} ({self.dim} dimensions)")

    @property
    def field(self):
        return f"emb_{self.provider}"   # each provider gets its own field and its own index

    def _use_local(self):
        from sentence_transformers import SentenceTransformer
        self._local = SentenceTransformer(config.LOCAL_MODEL)
        self.provider, self.dim = "local", config.LOCAL_DIM

    def _wait_for_slot(self):
        """Stay under Voyage's free-tier request limit."""
        with self._lock:
            now = time.time()
            self._calls = [t for t in self._calls if now - t < 60]
            if len(self._calls) >= config.VOYAGE_MAX_CALLS_PER_MIN:
                time.sleep(60 - (now - self._calls[0]) + 0.5)
            self._calls.append(time.time())

    def embed(self, texts):
        texts = [t[:2000] for t in texts]
        if self.cache is None:
            return self._embed(texts)
        import hashlib
        keys = [hashlib.sha1(f"{self.provider}|{t}".encode()).hexdigest() for t in texts]
        found = {d["_id"]: d["v"] for d in self.cache.find({"_id": {"$in": keys}})}
        first = {}
        for i, k in enumerate(keys):
            if k not in found:
                first.setdefault(k, i)     # the same text twice in one batch is embedded (and saved) once
        missing = list(first.values())
        if missing:
            provider = self.provider
            new = self._embed([texts[i] for i in missing])
            if self.provider == provider:   # don't save vectors from a model we switched away from mid-call
                try:
                    self.cache.insert_many([{"_id": keys[i], "v": v} for i, v in zip(missing, new)], ordered=False)
                except BulkWriteError:     # another thread saved some of them first: fine
                    pass
            if self.provider != provider:   # switched mid-call: old and new vectors can't be mixed, so redo them all
                return self._embed(texts)
            for i, v in zip(missing, new):
                found[keys[i]] = v
        return [found[k] for k in keys]

    def _embed(self, texts):
        if self.provider == "voyage":
            for attempt in range(4):
                try:
                    self._wait_for_slot()
                    r = self._voyage.embed(texts, model=config.VOYAGE_MODEL,
                                           output_dimension=config.VOYAGE_DIM)  # no input_type: we compare posts with posts
                    return r.embeddings
                except Exception as e:
                    rate_limited = "RateLimit" in type(e).__name__ or "429" in str(e)
                    if rate_limited and attempt < 3:
                        print("[embed] Voyage rate limit hit; waiting 20s and retrying")
                        time.sleep(20)
                        continue
                    if attempt < 3 and any(w in type(e).__name__ for w in ("Connection", "Timeout", "ServiceUnavailable", "ServerError")):
                        # a short internet drop: wait 2, 4, 8 s and try again before giving up on Voyage
                        print(f"[embed] Voyage unreachable ({type(e).__name__}); retrying in {2 ** (attempt + 1)}s")
                        time.sleep(2 ** (attempt + 1))
                        continue
                    print(f"[embed] Voyage failed ({type(e).__name__}); switching to local model for the rest of this run")
                    self._use_local()
                    break
        return self._local.encode(texts, normalize_embeddings=True).tolist()
