"""Topic matching with background normalisation: the reranker's raw score means different things for different
topics (broad topics like "sport" score everything higher). Each topic is also scored against 100 unrelated
newsroom headlines (one reranker call per topic), and a story's score becomes a robust z-score against that
background: (score - median) / (1.4826 x MAD). Compared with the raw score on the fresh test (17 topics x 29
headlines, never used to choose anything), cut-offs chosen leaving each topic out."""
import json, os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, config, voyageai
from db import get_db
from sklearn.metrics import roc_auc_score
R = json.load(open("experiments/results/topics_fresh.json")); rows, docs = R["rows"], R["docs"]
test_texts = set(docs.values())
CACHE = "data/topics_bg_scores.json"; C = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
pool = [max(p["text"], p.get("link") or "", key=len)[:400] for p in get_db().outlet_posts.find({}, {"text": 1, "link": 1})]
pool = [t for t in dict.fromkeys(pool) if t not in test_texts and len(t) > 40]
random.Random(0).shuffle(pool); bg = pool[:100]
vo = voyageai.Client(api_key=config.VOYAGE_API_KEY, max_retries=3)
for topic in sorted({r[0] for r in rows}):
    if topic in C: continue
    r = vo.rerank(query=topic, documents=bg, model=config.VOYAGE_RERANK_MODEL)
    C[topic] = [x.relevance_score for x in r.results]
    json.dump(C, open(CACHE, "w")); print("background", topic, flush=True); time.sleep(21)
def z(topic, s):
    b = np.array(C[topic]); med = np.median(b); mad = 1.4826 * np.median(np.abs(b - med))
    return (s - med) / max(mad, 1e-3)
y = np.array([r[2] for r in rows]); raw = np.array([r[3] for r in rows]); zz = np.array([z(r[0], r[3]) for r in rows])
topics = np.array([r[0] for r in rows]); P = int(y.sum())
print(f"{len(rows)} pairs, {P} right. AUC raw {roc_auc_score(y, raw):.3f}, background z {roc_auc_score(y, zz):.3f}")
def loo(sc):
    tp = fp = 0
    for t in np.unique(topics):
        tr = topics != t; best = None
        for c in np.unique(sc[tr]):
            a = ((sc[tr] >= c) & (y[tr] == 1)).sum(); b = ((sc[tr] >= c) & (y[tr] == 0)).sum(); f1 = 2 * a / (2 * a + b + (y[tr].sum() - a))
            if best is None or f1 > best[0]: best = (f1, c)
        te = topics == t; tp += int(((sc[te] >= best[1]) & (y[te] == 1)).sum()); fp += int(((sc[te] >= best[1]) & (y[te] == 0)).sum())
    return tp, fp
print("raw score, cut 0.45 (current):", int(((raw >= .45) & (y == 1)).sum()), "caught,", int(((raw >= .45) & (y == 0)).sum()), "wrong")
print("raw score, cut chosen leaving each topic out: caught %d, wrong %d" % loo(raw))
print("background z, cut chosen leaving each topic out: caught %d, wrong %d" % loo(zz))
for c in (2, 3, 4, 5, 6):
    print(f"  z >= {c}: caught {int(((zz >= c) & (y == 1)).sum())}/{P}, wrong {int(((zz >= c) & (y == 0)).sum())}")
