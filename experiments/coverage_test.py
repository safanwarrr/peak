"""Which newsrooms covered this story? Old rule (any of the story's words in the headline) vs BM25 (Robertson &
Sparck Jones ranking, query = title + one-liner + words) vs BM25 shortlist re-read by Voyage's reranker.
398 newsroom posts recorded on 15 and 18 Dec 2026; 12 stories: 4 one-liners written by Peak's AI on those days,
8 written by hand in the same style for stories Peak didn't explain then (marked hand=True). Labels by reading.
  python experiments/coverage_test.py          (RERANK=1 also calls Voyage: one call per story)"""
import json, math, os, re, sys, time
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import newsrooms
from sklearn.metrics import roc_auc_score
O = json.load(open("data/outlet_posts_test.json"))
day = lambda x: datetime.fromtimestamp(x["time_us"] / 1e6, timezone.utc).day
S = [  # (day, title, one_line, terms, positives, hand-written?)
 (15, "Alex Pretti Murder Charges", "People discuss the charging of a Border Patrol agent for the killing of ICU nurse Alex Pretti in Minnesota", ["pretti", "alex"], {2}, False),
 (15, "Bluesky Edit Feature", "Users discuss the new post-editing button, its limits, potential abuse, and share demos and frustrations", ["edit"], set(), False),
 (15, "Area Forecast Discussions", "Meteorologists share automated area forecast discussions and warnings via IEMbot on Dec 15, 2026", ["area forecast", "forecast", "discussion", "additional"], set(), False),
 (18, "Weather Forecast Details", "Automated weather bots posting area forecast discussions and wind gust data with extra details tags", ["additional", "details"], set(), False),
 (15, "Rubio Lavrov Meeting", "Questions over a social meeting between Marco Rubio's team and Russia's Sergei Lavrov", ["rubio", "lavrov"], {7}, True),
 (15, "The Archers", "Radio 4 listeners react to tonight's episode of The Archers", ["#thearchers"], set(), True),
 (18, "Plan to Abolish the Lords", "UK Prime Minister Andy Burnham plans to abolish the House of Lords and replace it with an elected senate", ["lords", "constitutional", "elected"], {133, 156, 173, 191, 226, 374, 130}, True),
 (18, "Japan Earthquake", "A magnitude 7.2 earthquake struck off Hokkaido, Japan, prompting tsunami warnings", ["earthquake", "tsunami"], {246, 397}, True),
 (18, "Epstein Veto Override", "Congress overrode Trump's veto of the bill to release the Epstein files", ["epstein files", "republicans", "gop"], {92, 121, 128, 216, 217, 226, 325}, True),
 (18, "Farm Bill Passes", "The US Senate passed a five-year farm bill that delays cuts to SNAP food aid", ["farm bill", "farmers"], {364, 366, 367, 368, 376}, True),
 (18, "US Plans for Cuba", "Reports say the US military is planning a possible operation in Cuba", ["cuba"], {340}, True),
 (18, "Nasdaq Trading Halts", "Nasdaq paused trading in several stocks after sudden price swings", ["nasdaq", "trading halted", "halted"], set(), True),
]
STOP = set("a an the of to in on for and or with by at from as is are was were be it its this that after over new says say said than but not who what why how will has have had about into up out off more most".split())
tok = lambda s: [w for w in re.findall(r"[a-z0-9']+", s.lower()) if w not in STOP and len(w) > 1]

def bm25(query, docs, k1=1.2, b=0.75):
    D = [tok(d) for d in docs]; N = len(D); avg = sum(map(len, D)) / max(N, 1)
    df = {}
    for d in D:
        for w in set(d): df[w] = df.get(w, 0) + 1
    out = []
    for d in D:
        s = 0.0
        for w in set(tok(query)):
            f = d.count(w)
            if f: s += math.log(1 + (N - df[w] + 0.5) / (df[w] + 0.5)) * f * (k1 + 1) / (f + k1 * (1 - b + b * len(d) / avg))
        out.append(s)
    return np.array(out)

rows = []   # (story, post index, old, bm25, label)
for si, (d, title, line, terms, pos, hand) in enumerate(S):
    idx = [i for i, x in enumerate(O) if day(x) == d]
    docs = [O[i]["text"] for i in idx]
    sc = bm25(f"{title} {line} {' '.join(terms)}", docs)
    pats = newsrooms._patterns(terms)
    for j, i in enumerate(idx):
        hay = (O[i]["text"] + " " + O[i]["link"]).lower()
        rows.append((si, i, any(r.search(hay) for r in pats), sc[j], i in pos))
R = np.array([(r[0], r[1], r[2], r[3], r[4]) for r in rows], dtype=float)
y = R[:, 4].astype(bool); P = int(y.sum())
old = R[:, 2].astype(bool)
print(f"{len(S)} stories, {len(rows)} story-post pairs, {P} right pairs")
print(f"OLD (word in headline): caught {int((old & y).sum())}/{P}, wrong {int((old & ~y).sum())}")
print(f"BM25 AUC {roc_auc_score(y, R[:, 3]):.3f}")
# cut chosen leaving each story out (fair), normalised per story by its best score
def norm(col):
    out = R[:, col].copy()
    for si in range(len(S)):
        m = R[:, 0] == si; out[m] = out[m] / max(out[m].max(), 1e-9) * (out[m].max() > 0)
    return out
bm = R[:, 3]
caught = wrong = 0
for si in range(len(S)):
    tr = R[:, 0] != si; best = None
    for c in np.unique(bm[tr]):
        tp = ((bm[tr] >= c) & y[tr]).sum(); fp = ((bm[tr] >= c) & ~y[tr]).sum(); f1 = 2 * tp / (2 * tp + fp + (y[tr].sum() - tp))
        if best is None or f1 > best[0]: best = (f1, c)
    te = R[:, 0] == si
    caught += int(((bm[te] >= best[1]) & y[te]).sum()); wrong += int(((bm[te] >= best[1]) & ~y[te]).sum())
print(f"BM25, cut chosen leaving each story out: caught {caught}/{P}, wrong {wrong}")
if os.environ.get("RERANK"):
    import voyageai, config
    vo = voyageai.Client(api_key=config.VOYAGE_API_KEY, max_retries=2)
    cache = "data/coverage_rerank_cache.json"; C = json.load(open(cache)) if os.path.exists(cache) else {}
    rr = np.zeros(len(rows))
    for si, (d, title, line, terms, pos, hand) in enumerate(S):
        m = np.nonzero(R[:, 0] == si)[0]; top = m[np.argsort(-bm[m])[:10]]; top = [k for k in top if bm[k] > 0]
        key = f"{si}"
        if key not in C and not top: C[key] = {}
        if key not in C:
            r = vo.rerank(query=f"{title}: {line}", documents=[O[int(R[k, 1])]["text"] for k in top], model=config.VOYAGE_RERANK_MODEL)
            C[key] = {str(int(R[top[x.index], 1])): x.relevance_score for x in r.results}
            json.dump(C, open(cache, "w")); time.sleep(21)
        for k in top: rr[k] = C[key].get(str(int(R[k, 1])), 0)
    print(f"BM25 top-10 + reranker AUC {roc_auc_score(y, rr):.3f}")
    caught = wrong = 0; cuts = []
    for si in range(len(S)):
        tr = R[:, 0] != si; best = None
        for c in np.unique(rr[tr][rr[tr] > 0]):
            tp = ((rr[tr] >= c) & y[tr]).sum(); fp = ((rr[tr] >= c) & ~y[tr]).sum(); f1 = 2 * tp / (2 * tp + fp + (y[tr].sum() - tp))
            if best is None or f1 > best[0]: best = (f1, c)
        cuts.append(best[1]); te = R[:, 0] == si
        caught += int(((rr[te] >= best[1]) & y[te]).sum()); wrong += int(((rr[te] >= best[1]) & ~y[te]).sum())
    print(f"BM25 + reranker, cut chosen leaving each story out: caught {caught}/{P}, wrong {wrong}; cuts {min(cuts):.3f}-{max(cuts):.3f}")
    for si in range(len(S)):
        m = np.nonzero((R[:, 0] == si) & (rr > 0))[0]
        print(" ", S[si][1][:24].ljust(24), [(round(rr[k], 2), "Y" if y[k] else "n") for k in m[np.argsort(-rr[m])][:6]])
    print("\nword rule, with the reranker as a veto (cut chosen leaving each story out):")
    caught = wrong = 0; cuts = []
    for si in range(len(S)):
        tr = R[:, 0] != si; best = None
        for c in np.r_[0, np.unique(rr[tr])]:
            hit = old[tr] & (rr[tr] >= c)
            tp = (hit & y[tr]).sum(); fp = (hit & ~y[tr]).sum(); f1 = 2 * tp / (2 * tp + fp + (y[tr].sum() - tp))
            if best is None or f1 > best[0]: best = (f1, c)
        cuts.append(best[1]); te = R[:, 0] == si; hit = old[te] & (rr[te] >= best[1])
        caught += int((hit & y[te]).sum()); wrong += int((hit & ~y[te]).sum())
    print(f"caught {caught}/{P}, wrong {wrong}; cuts {min(cuts):.3f}-{max(cuts):.3f}")
    for k in np.nonzero(old & ~y)[0]: print("  old wrong:", S[int(R[k,0])][1], "|", O[int(R[k,1])]["text"][:80], "| rerank", round(rr[k], 2))
    for k in np.nonzero(~old & y)[0]: print("  old missed:", S[int(R[k,0])][1], "|", O[int(R[k,1])]["text"][:80], "| rerank", round(rr[k], 2))
