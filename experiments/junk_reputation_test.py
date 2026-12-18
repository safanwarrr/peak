"""Account reputation for the junk filter (Beta-Binomial). Each account starts at Beta(a0, b0) and every flag
its posts appear in adds 1 to 'junk' or 'real'. New clue for a flag: share of its posts from accounts whose
posterior junk probability is above 0.5. Tested honestly in time order: each flag only sees reputations built
from EARLIER flags. Two versions of where the junk/real counts come from:
  oracle : the labels (what journalists' votes would give)
  self   : Peak's own verdict without this clue (hide if P > 0.9 = junk, P < 0.5 = real), what runs unattended
Then logistic regression, leave-one-out, as before."""
import json, os, sys
from collections import defaultdict
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import junk
from sklearn.linear_model import LogisticRegression
A0, B0 = 0.5, 2.0
rows = json.load(open("junk_labels.json"))["rows"]
posts = {}
for f in json.load(open("experiments/results/flags_all.json")) + json.load(open("experiments/results/flags_raw_20261218_full.json")):
    posts[(f["term"], f["minute"])] = f["posts"]
order = sorted(range(len(rows)), key=lambda i: rows[i]["minute"])
X0 = np.array([junk._x(r["features"]) for r in rows]); Y = np.array([r["y_junk"] for r in rows])
clock = np.array([r["features"]["clock"] >= 3 for r in rows])
def loo(X, C=3):
    q = np.zeros(len(Y))
    for i in range(len(Y)):
        m = np.ones(len(Y), bool); m[i] = False
        q[i] = LogisticRegression(C=C, max_iter=5000).fit(X[m], Y[m]).predict_proba(X[i:i + 1])[0, 1]
    return np.where(clock, np.maximum(q, .99), q)
base = loo(X0)
def report(name, q):
    print(f"{name:28} real kept {int(((q <= .9) & (Y == 0)).sum())}/{int((Y == 0).sum())}, junk hidden {int(((q > .9) & (Y == 1)).sum())}/{int((Y == 1).sum())}"
          f", real warned {int(((q > .75) & (q <= .9) & (Y == 0)).sum())}")
report("without reputation", base)
for mode in ("oracle", "self"):
    rep = defaultdict(lambda: [0, 0]); feat = np.zeros(len(rows)); done_min = {}
    pending = []          # flags of the same minute only count once that minute is over
    last = None
    for i in order:
        r = rows[i]
        if r["minute"] != last:
            for k, lab in pending:
                for d in {p["did"] for p in posts.get((rows[k]["term"], rows[k]["minute"]), [])}:
                    rep[d][0 if lab else 1] += 1
            pending, last = [], r["minute"]
        ps = posts.get((r["term"], r["minute"]), [])
        bad = [p for p in ps if (rep[p["did"]][0] + A0) / (sum(rep[p["did"]]) + A0 + B0) > 0.5]
        feat[i] = len(bad) / max(1, len(ps))
        lab = Y[i] if mode == "oracle" else (1 if base[i] > .9 else 0 if base[i] < .5 else None)
        if lab is not None: pending.append((i, lab))
    q = loo(np.c_[X0, feat])
    report(f"with reputation ({mode})", q)
    print("   clue on real flags: max", round(feat[Y == 0].max(), 2), "| junk flags with clue > 0.3:", int(((feat > .3) & (Y == 1)).sum()))
    print("   still shown junk:", [(rows[i]["term"], round(q[i], 2)) for i in range(len(Y)) if Y[i] == 1 and q[i] <= .9])
    for cut in (0.2, 0.3, 0.5):
        r2 = np.where(feat >= cut, np.maximum(base, .99), base)
        report(f"   rule: >= {cut:.0%} known-bot posts", r2)
    print("   still shown with the 30% rule:", [(rows[i]["term"], round(feat[i], 2)) for i in range(len(Y)) if Y[i] == 1 and max(base[i], .99 if feat[i] >= .3 else 0) <= .9])
