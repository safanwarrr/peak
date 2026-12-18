"""Follow your beat: a journalist names topics ("UK politics", "Premier League"), and only gets alerts for
stories about them.

Matching has no fixed cut-off. A story matches a beat when either
  - the beat describes it at least as well as any of Peak's 11 general categories does, or
  - it is unusually close to the beat compared with the beat's closeness to recent stories (2+ standard
    deviations above their average; needs 10+ recent stories), the same "surprise" idea Peak uses for words.
All compared as embeddings, by cosine similarity.

Each beat then learns from its journalist with Rocchio relevance feedback (a classic search-engine method):
"Useful" moves the beat towards that story, "Not my beat" moves it away (textbook weights 0.75 and 0.15).
If embeddings are unavailable, a beat falls back to matching its words in the story's title and summary."""
import numpy as np

CATEGORIES = {
    "news": "general breaking news", "politics": "politics and government", "sports": "sports matches and athletes",
    "entertainment": "TV, films and celebrities", "music": "music, songs and artists", "tech": "technology and apps",
    "gaming": "video games", "science": "science and space", "weather": "weather and storms",
    "meme": "internet memes and jokes", "other": "everyday chat",
}
BETA, GAMMA = 0.75, 0.15   # Rocchio's standard weights for "useful" and "not my beat"


def unit(v):
    v = np.asarray(v, dtype=float)
    n = np.linalg.norm(v)
    return v / n if n else v


class Beats:
    def __init__(self, emb):
        self.emb = emb
        self._anchors = None

    def anchors(self):
        if self._anchors is None:
            vecs = self.emb.embed(list(CATEGORIES.values()))
            self._anchors = np.array([unit(v) for v in vecs])
        return self._anchors

    def vector(self, text):
        try:
            return [float(x) for x in unit(self.emb.embed([text])[0])]
        except Exception as e:
            print(f"[beats] couldn't embed {text!r}: {e!r}")
            return None

    def story_vector(self, db, trend):
        docs = list(db.trend_posts.find({"trend_id": trend["_id"], self.emb.field: {"$exists": True}},
                                        {self.emb.field: 1}).limit(30))
        if not docs:
            return None
        return unit(np.mean([d[self.emb.field] for d in docs], axis=0))

    def match(self, beats, trend, story_vec, recent_vecs=()):
        """The beat this story belongs to, or None. recent_vecs: vectors of other recent stories."""
        best = None
        R = np.array(recent_vecs) if len(recent_vecs) >= 10 else None
        for i, b in enumerate(beats):
            if b.get("vec") and story_vec is not None and b.get("model") == self.emb.provider:
                bv = unit(b["vec"])
                s = float(bv @ story_vec)
                rival = float((self.anchors() @ story_vec).max())
                unusual = False
                if R is not None:
                    others = R @ bv
                    unusual = s >= others.mean() + 2 * others.std()
                if (s >= rival or unusual) and (best is None or s > best[1]):
                    best = (i, s)
            else:   # no embedding: plain words
                hay = " ".join([trend.get("title") or "", trend.get("one_line") or "", *trend.get("terms", [])]).lower()
                if all(w in hay for w in b["text"].lower().split()):
                    best = best or (i, 0.0)
        return None if best is None else best[0]

    @staticmethod
    def feedback(beat, story_vec, useful):
        """Rocchio: nudge the beat towards (useful) or away from (not my beat) this story."""
        if not beat.get("vec") or story_vec is None:
            return beat
        v = unit(beat["vec"]) + (BETA if useful else -GAMMA) * story_vec
        beat["vec"] = [float(x) for x in unit(v)]
        beat["nudges"] = beat.get("nudges", 0) + 1
        return beat
