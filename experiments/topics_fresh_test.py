"""Fresh topic-matching test: 29 real headlines posted by news outlets on 18 Dec 2026 (never used to choose the
0.45 cut-off) x 16 journalist topics, scored by the same reranker Peak uses. Labels written by Claude before
scoring; borderline pairs are left out. Reports AUC, and caught / wrong at 0.45 and at the best cut."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config, voyageai
from db import get_db
from sklearn.metrics import roc_auc_score
PAT = dict(A=r"override President Trump.s veto", B=r"abolishing the unelected House of Lords", C=r"magnitude 7.2 shakes", D=r"Ukraine strikes key bridge",
           E=r"Mangione to face sentencing Friday", F=r"BOJ raises interest rates", G=r"Marseille must play", H=r"NBA plans to return",
           I=r"Ferrari's head of track engineering", J=r"hit TikTok with a record fine", K=r"People of the Year: Dario", L=r"first MERS cases",
           M=r"India coal mine blast kills 42", N=r"abandons it to fund the BBC", O=r"Best films of 2026 in the UK", P=r"The best albums of 2026",
           Q=r"could be stormy ahead of Christmas", R=r"Grand Theft Auto VI spending", S=r"migrants, including children, drown", T=r"Ford recalls",
           U=r"superconducts at a record", V=r"baby girl dies from cold in Gaza", W=r"killed by tiger in UK", X=r"Bitcoin likely to remain",
           Y=r"Jack Black hints", Z=r"100 cyber-attacks a week", AA=r"How long can US hold out in Hormuz", AB=r"drops clean energy target",
           AC=r"British cycling.s new star")
YES = {"UK politics": "B N AB", "US politics": "A", "natural disasters": "C", "war in Ukraine": "D", "football": "G",
       "Formula 1": "I", "artificial intelligence": "K", "public health and disease outbreaks": "L",
       "Middle East conflict": "V AA", "climate and energy": "AB", "film and TV": "O Y", "crime and courts": "E",
       "markets and economy": "F X R", "technology regulation": "J", "immigration": "S", "sport": "G H I AC", "music": "P"}
MAYBE = {"climate and energy": "AA Q", "film and TV": "N", "natural disasters": "Q M", "markets and economy": "AA T",
         "UK politics": "R Z W", "crime and courts": "W", "technology regulation": "Z", "artificial intelligence": "Z"}
CACHE = "data/topics_fresh_scores.json"
db = get_db(); seen = []
docs = {}
for k, rx in PAT.items():
    p = db.outlet_posts.find_one({"$or": [{"text": {"$regex": rx}}, {"link": {"$regex": rx}}]})
    docs[k] = max(p["text"], p.get("link") or "", key=len)[:400]
if os.getenv("SHOW"): [print(k, v[:100].replace("\n", " ")) for k, v in docs.items()]; sys.exit()
scores = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
vo = voyageai.Client(api_key=config.VOYAGE_API_KEY, max_retries=3)
keys = list(docs)
for topic in YES:
    if topic in scores: continue
    r = vo.rerank(query=topic, documents=[docs[k] for k in keys], model=config.VOYAGE_RERANK_MODEL)
    scores[topic] = {keys[x.index]: x.relevance_score for x in r.results}
    json.dump(scores, open(CACHE, "w"), indent=1); print("scored", topic, flush=True); time.sleep(21)
y, s, rows = [], [], []
for topic, yes in YES.items():
    for k in keys:
        if k in MAYBE.get(topic, "").split(): continue
        lab = int(k in yes.split()); y.append(lab); s.append(scores[topic][k]); rows.append((topic, k, lab, scores[topic][k]))
def at(cut):
    tp = sum(1 for _, _, l, v in rows if l and v >= cut); fp = sum(1 for _, _, l, v in rows if not l and v >= cut)
    return tp, fp
P = sum(y)
print(f"pairs {len(y)} ({P} right matches), AUC {roc_auc_score(y, s):.3f}")
for c in (0.45,):
    tp, fp = at(c); print(f"cut {c}: caught {tp}/{P}, wrong {fp}")
best = max(sorted(set(s)), key=lambda c: 2 * at(c)[0] / (P + at(c)[0] + at(c)[1]))
tp, fp = at(best); print(f"best-F1 cut {best:.2f}: caught {tp}/{P}, wrong {fp}")
print("missed at 0.45:", [(t, docs[k][:60], round(v, 2)) for t, k, l, v in rows if l and v < 0.45])
print("wrong at 0.45:", [(t, docs[k][:60], round(v, 2)) for t, k, l, v in rows if not l and v >= 0.45])
json.dump({"rows": rows, "docs": docs}, open("experiments/results/topics_fresh.json", "w"), indent=1)
