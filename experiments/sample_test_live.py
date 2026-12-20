"""Same comparison on the REAL post pools Peak stored for every live story (trend_posts, with the vectors Peak used).
Prints both titles side by side so they can be labelled clear/vague by reading."""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from db import get_db
from explainer import Explainer
from trends import is_nsfw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sample_test import old, new
db = get_db(); ex = Explainer(cache={}); ex.store = None
out = []
for t in db.trends.find({"title": {"$exists": True}}).sort("created_at", 1):
    docs = [d for d in db.trend_posts.find({"trend_id": t["_id"]}) if not is_nsfw(d)]
    field = next((f for f in ("embedding_voyage", "embedding_local", "embedding") if docs and f in docs[0]), None)
    if field is None:
        field = next((k for k in docs[0] if k.startswith("emb")), None) if docs else None
    if not field or len(docs) < 3: continue
    docs = [d for d in docs if field in d]
    V = np.array([d[field] for d in docs], float); V /= np.linalg.norm(V, axis=1, keepdims=True)
    row = {"terms": t["terms"][:3], "n": len(docs), "live": t.get("title")}
    for name, pick in (("old", old), ("new", new)):
        r = ex.explain(t["terms"] + [name + "2"], [docs[i] for i in pick(V)])
        row[name] = f'{r.get("title")} | {r.get("one_line")}'
    out.append(row); print(json.dumps(row, ensure_ascii=False), flush=True)
json.dump(out, open("experiments/results/sample_test_live.json", "w"), indent=1)
