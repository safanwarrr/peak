"""Which posts should the AI see? Old picker: farthest-point (most VARIED posts) among the 60 nearest the centre;
with a common word ("Nick", "Roy") that drags in the word's everyday chatter, so the AI says "various Nicks".
New picker: kernel density (mean cosine similarity to each post's 10 nearest neighbours: a burst is a tight cluster,
background chatter is scattered), then Maximal Marginal Relevance (Carbonell & Goldstein 1998) with density as the
relevance, lambda 0.7, so near-copies are still avoided. Measured: real Groq titles for both pickers on every
story-sized flag group from 18-19 Dec, labelled by what the posts are actually about."""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sentence_transformers import SentenceTransformer
from explainer import Explainer
def old(V, k=15):
    c = V.mean(0); order = np.argsort(-(V @ c))[:60]; W = V[order]; picked = [0]
    while len(picked) < min(k, len(W)):
        s = (W @ W[picked].T).max(1); s[picked] = np.inf; picked.append(int(s.argmin()))
    return [order[i] for i in picked]
def new(V, k=15, nn=10, lam=0.7):
    S = V @ V.T; np.fill_diagonal(S, -1)
    dens = np.sort(S, 1)[:, -min(nn, len(V) - 1):].mean(1)
    picked = [int(dens.argmax())]
    while len(picked) < min(k, len(V)):
        red = S[:, picked].max(1); score = lam * dens - (1 - lam) * red; score[picked] = -np.inf
        picked.append(int(score.argmax()))
    return picked
if __name__ != "__main__": cases = []
else: cases = [("flags_raw_20261218_full.json", ["roy"], "Roy Wood on Top of the Pops"),
         ("flags_raw_20261219.json", ["anderson"], "Josh Anderson's big hit (hockey)"),
         ("flags_raw_20261219.json", ["marsh", "nick marsh", "nick"], "Nick Marsh stepping out of bounds (football)"),
         ("flags_raw_20261219.json", ["caufield", "cole"], "Cole Caufield goal"),
         ("flags_raw_20261219.json", ["charlie becker", "charlie", "becker"], "Charlie Becker touchdown"),
         ("flags_raw_20261219.json", ["hoover", "josh hoover", "josh"], "Josh Hoover (BYU QB) pick six"),
         ("flags_raw_20261219.json", ["ref", "pick six", "byu", "indiana"], "BYU vs Indiana"),
         ("flags_raw_20261219.json", ["matt turner", "matt"], "Matt Turner saves (MLS Cup)"),
         ("flags_raw_20261219.json", ["benny"], "Benny (unclear)"),
         ("flags_raw_20261219.json", ["vancouver", "whitecaps"], "Whitecaps goal (MLS Cup)"),
         ("flags_raw_20261219.json", ["bulls"], "Bulls beat Spurs")]
m = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2") if cases else None
ex = Explainer(cache={}); ex.store = None
dumps = {}
out = []
for f, terms, truth in cases:
    fl = dumps.setdefault(f, json.load(open(f"experiments/results/{f}")))
    posts, seen = [], set()
    for x in fl:
        if x["term"] in terms:
            for p in x["posts"]:
                if p["text"] not in seen: seen.add(p["text"]); posts.append(p)
    V = m.encode([p["text"] for p in posts], normalize_embeddings=True)
    row = {"truth": truth, "n": len(posts)}
    for name, pick in (("old", old), ("new", new)):
        r = ex.explain(terms + [name], [posts[i] for i in pick(V)])   # name in key: no cache sharing
        row[name] = f'{r.get("title")} | {r.get("one_line")}'
    out.append(row); print(json.dumps(row, ensure_ascii=False), flush=True)
json.dump(out, open("experiments/results/sample_test.json", "w"), indent=1)
