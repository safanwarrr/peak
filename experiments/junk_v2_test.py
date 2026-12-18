"""Junk filter v2: which clue separates real stories from bots, tested on all 97 recorded flags (labelled by
reading their posts). Logistic regression, leave-one-out; reports real stories kept and junk removed at a
cost-sensitive hide rule (hide only when P(junk) > 0.9)."""
import json, os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import junk
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

REAL = {2, 12, 41, 45, 58, 59, 60, 61, 62, 63}   # human conversation: The Archers x2, edit button x2, Pretti x4, morning, Pokemon
flags = json.load(open("experiments/results/flags_all.json"))
y = np.array([0 if i in REAL else 1 for i in range(len(flags))])   # 1 = junk
URL = re.compile(r"\b(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})/", re.I)

def feats(f):
    posts = f["posts"]; texts = [p["text"] for p in posts]; dids = [p["did"] for p in posts]
    base = junk.features(posts, f["clock"])
    sets = [junk._words(t) for t in texts]
    # among near-copies: how many come from different accounts AND share a news link (people passing on the same article)
    copy_idx = [i for i, a in enumerate(sets) if a and any(j != i and b and len(a & b) / len(a | b) >= 0.6 for j, b in enumerate(sets))]
    linked = [i for i in copy_idx if posts[i]["link"] or URL.search(texts[i])]
    shared = len({dids[i] for i in linked}) / max(1, len(posts))
    # templates: near-copies whose exact text differs (numbers/codes swapped) vs exact repeats
    exact = sum(1 for i in copy_idx if texts.count(texts[i]) > 1) / max(1, len(copy_idx))
    hashtags = np.mean([len(re.findall(r"#\w+", t)) for t in texts])
    return {**base, "shared": round(shared, 3), "template": round(1 - exact, 3) if copy_idx else 0.0, "hashtags": float(hashtags),
            "authors": len(set(dids)) / max(1, len(dids))}

F = [feats(f) for f in flags]
for i in sorted(REAL) + [74, 82, 87, 70, 96]:
    print(f'{"REAL" if i in REAL else "junk"} {flags[i]["term"][:16]:16}', F[i])

def X(cols): return np.array([[min(f[c], 6) / 6 if c == "clock" else min(f[c], 10) / 10 if c == "hashtags" else f[c] for c in cols] for f in F])
def loo(cols, C=1.0):
    p = np.zeros(len(y)); Xa = X(cols)
    for i in range(len(y)):
        m = np.ones(len(y), bool); m[i] = False
        p[i] = LogisticRegression(C=C, class_weight="balanced").fit(Xa[m], y[m]).predict_proba(Xa[i:i + 1])[0, 1]
    return p
print()
old = np.array([junk.Judge(None).verdict(f)["junk"] for f in F])
print(f"OLD mixture model: real kept {sum(1 for i in REAL if not old[i])}/{len(REAL)}, junk removed {sum(old[y == 1])}/{sum(y)}")
best = None
for cols in (["copy", "voices", "clock"], ["copy", "voices", "clock", "shared"], ["copy", "voices", "clock", "template"],
             ["copy", "voices", "clock", "shared", "template"], ["copy", "voices", "clock", "shared", "template", "hashtags"]):
    p = loo(cols)
    for cut in (0.5, 0.9):
        kept = sum(1 for i in REAL if p[i] <= cut); rem = int(sum((p > cut)[y == 1]))
        print(f"{'+'.join(cols):45} AUC {roc_auc_score(y, p):.3f}  hide if P>{cut}: real kept {kept}/{len(REAL)}, junk removed {rem}/{sum(y)}")
json.dump({"features": F, "y": y.tolist()}, open("experiments/results/junk_v2_features.json", "w"))

print("\nregularisation search (leave-one-out, so no peeking):")
def loo2(cols, C, cw):
    p = np.zeros(len(y)); Xa = X(cols)
    for i in range(len(y)):
        m = np.ones(len(y), bool); m[i] = False
        p[i] = LogisticRegression(C=C, class_weight=cw, max_iter=5000).fit(Xa[m], y[m]).predict_proba(Xa[i:i + 1])[0, 1]
    return p
for cols in (["copy", "voices", "clock"], ["copy", "voices", "clock", "shared", "hashtags"], ["copy", "voices", "clock", "shared", "template", "hashtags"]):
    for C in (1, 10, 100, 1000):
        for cw in (None, "balanced"):
            p = loo2(cols, C, cw)
            kept = sum(1 for i in REAL if p[i] <= 0.9); rem = int(sum((p > 0.9)[y == 1]))
            lost = [flags[i]["term"] for i in REAL if p[i] > 0.9]
            print(f"{'+'.join(cols):42} C={C:<5} {str(cw):8} AUC {roc_auc_score(y, p):.3f} | P>0.9: real kept {kept}/10, junk removed {rem}/87 {lost}")

print("\nwith the schedule rule (burst at this time in 3+ of the last 6 hours = junk) on top:")
sched = np.array([f["clock"] >= 3 for f in F])
for cols, C in ((["copy", "voices", "clock", "shared", "hashtags"], 1), (["copy", "voices", "clock", "shared", "hashtags"], 3),
                (["copy", "voices", "clock", "shared", "hashtags"], 10)):
    p = np.maximum(loo2(cols, C, None), np.where(sched, 0.99, 0))
    for cut in (0.8, 0.9, 0.95):
        kept = sum(1 for i in REAL if p[i] <= cut); rem = int(sum((p > cut)[y == 1]))
        through = sorted({flags[i]["term"] for i in range(len(y)) if y[i] == 1 and p[i] <= cut})
        print(f"C={C:<3} hide if P>{cut}: real kept {kept}/10, junk removed {rem}/87; let through: {through}")
