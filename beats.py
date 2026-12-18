"""Follow your beat: a journalist names topics ("UK politics", "radio dramas"), and only gets alerts for
stories about them.

Matching uses a cross-encoder (Voyage's reranker): it reads the topic and Peak's one-line explanation of the
story together and scores how relevant one is to the other (0-1). On a labelled test of real stories
(experiments/rerank_test.py: 8 stories x 14 topics) it ranked right pairs above wrong ones 99.4% of the time
(AUC 0.994); judged fairly (each topic left out when choosing the cut-off) it caught 17 of 18 with 2 wrong
alerts. The old embedding rule caught 5 with 13 wrong.

The cut-off starts at the value with the best F1 on that test (learned_settings.json "topic_cut"), then each
journalist gets their own: their "Useful" (1) and "Not my beat" (0) taps on topic alerts are fitted with
logistic regression on the score (Platt scaling), and their cut-off is where it predicts 50/50.

If the reranker can't be reached, matching falls back to embeddings (0.7 x explanation + 0.3 x posts
similarity vs Peak's general categories), and without embeddings to the topic's words."""
import numpy as np

CATEGORIES = {
    "news": "general breaking news", "politics": "politics and government", "sports": "sports matches and athletes",
    "entertainment": "TV, films and celebrities", "music": "music, songs and artists", "tech": "technology and apps",
    "gaming": "video games", "science": "science and space", "weather": "weather and storms",
    "meme": "internet memes and jokes", "other": "everyday chat",
}
import json
import os

import config


def _prior_cut():
    try:
        return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "learned_settings.json")))["topic_cut"]
    except Exception:
        return 0.45


PRIOR_CUT = _prior_cut()
MIN_EACH = 5            # taps of each kind before a journalist's own cut-off replaces the starting one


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

    def summary(self, trend):
        return ": ".join(x for x in (trend.get("title"), trend.get("one_line")) if x)

    def scores(self, db, trend, texts):
        """Reranker relevance (0-1) of each topic text to this story, cached on the story. None if unavailable."""
        summary = self.summary(trend)
        if not summary or not config.VOYAGE_API_KEY:
            return None
        have = dict((db.trends.find_one({"_id": trend["_id"]}, {"topic_scores": 1}) or {}).get("topic_scores") or {})
        todo = [t for t in dict.fromkeys(texts) if t not in have]
        try:
            import voyageai
            vo = voyageai.Client(api_key=config.VOYAGE_API_KEY, max_retries=2)
            for t in todo:   # one call per topic: the accurate way (the reversed, one-call-per-story way tested worse)
                self.emb._wait_for_slot()
                r = vo.rerank(query=t, documents=[summary], model=config.VOYAGE_RERANK_MODEL)
                have[t] = float(r.results[0].relevance_score)
        except Exception as e:
            print(f"[beats] reranker unavailable ({type(e).__name__}); using embeddings")
            return None
        finally:
            if todo:
                db.trends.update_one({"_id": trend["_id"]}, {"$set": {"topic_scores": have}})
        return have

    def match(self, beats, trend, db=None, cut=None, story_vec=None):
        """(index of the best-matching topic, its score), or (None, None)."""
        cut = PRIOR_CUT if cut is None else cut
        sc = self.scores(db, trend, [b["text"] for b in beats]) if db is not None else None
        if sc is not None:
            best = max(((i, sc[b["text"]]) for i, b in enumerate(beats) if sc.get(b["text"], 0) >= cut),
                       key=lambda x: x[1], default=(None, None))
            return best
        return self._fallback(beats, trend, story_vec), None

    def _fallback(self, beats, trend, story_vec):
        best = None
        sv = self.vector(self.summary(trend)) if self.summary(trend) else None
        views = [(w, unit(v)) for w, v in ((0.7, sv), (0.3, story_vec)) if v is not None]
        total = sum(w for w, _ in views)
        A = self.anchors() if views else None
        for i, b in enumerate(beats):
            if b.get("vec") and views and b.get("model") == self.emb.provider:
                bv = unit(b["vec"])
                s = sum(w * float(bv @ v) for w, v in views) / total
                rival = sum(w * float((A @ v).max()) for w, v in views) / total
                if s >= rival - 0.02 and (best is None or s > best[1]):
                    best = (i, s)
            else:   # no embedding: plain words
                hay = " ".join([trend.get("title") or "", trend.get("one_line") or "", *trend.get("terms", [])]).lower()
                if all(w in hay for w in b["text"].lower().split()):
                    best = best or (i, 0.0)
        return None if best is None else best[0]


def learn_cut(labels):
    """A journalist's own cut-off from their taps: labels = [(score, 1 useful / 0 not my beat)].
    Logistic regression of the label on the score (Platt scaling); the cut is where it predicts 50/50.
    Until there are MIN_EACH of each kind, the starting cut from the labelled test is used."""
    pos = sum(1 for _, y in labels if y == 1)
    if pos < MIN_EACH or len(labels) - pos < MIN_EACH:
        return PRIOR_CUT
    from sklearn.linear_model import LogisticRegression
    X = np.array([[s] for s, _ in labels])
    y = np.array([y for _, y in labels])
    m = LogisticRegression().fit(X, y)
    a, b = float(m.coef_[0][0]), float(m.intercept_[0])
    if a <= 0:      # higher scores aren't more useful for them (yet): keep the starting cut
        return PRIOR_CUT
    return float(np.clip(-b / a, 0.2, 0.8))
