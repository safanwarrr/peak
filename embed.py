"""Turns text into vectors (lists of numbers that capture meaning).
Uses Voyage AI if a key works; otherwise falls back to a local model, automatically."""
import threading
import time
import config


class Embedder:
    def __init__(self):
        self.provider, self.dim, self._local, self._voyage = None, None, None, None
        self._calls, self._lock = [], threading.Lock()
        if config.VOYAGE_API_KEY:
            try:
                import voyageai
                self._voyage = voyageai.Client(api_key=config.VOYAGE_API_KEY, max_retries=2)
                self._wait_for_slot()  # the test call counts towards the rate limit too
                self._voyage.embed(["test"], model=config.VOYAGE_MODEL, output_dimension=config.VOYAGE_DIM)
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
                    print(f"[embed] Voyage failed ({type(e).__name__}); switching to local model for the rest of this run")
                    self._use_local()
                    break
        return self._local.encode(texts, normalize_embeddings=True).tolist()
