"""Retrain the junk filter with the 18 Dec evening flags (16:15-23:30, labelled by reading their posts), after
first testing the current model on them (it never saw them). Flags from one burst with the same clues are kept
once, so one bot network can't outvote everything else. Writes junk_labels.json if run with SAVE=1."""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import junk
from sklearn.linear_model import LogisticRegression
fl = [f for f in json.load(open("experiments/results/flags_raw_20261218_full.json")) if f["minute"] >= "2026-12-18T16:15"]
AMBIGUOUS = {77, 101, 102}                     # a reposted ballet photo; "Taiwan isn't China" posted by many accounts
REAL = set(range(64, 101)) - AMBIGUOUS         # Top of the Pops chat, The Archers, the Mangione sentencing, #musicchallenge
new = []
for i, f in enumerate(fl):
    if i in AMBIGUOUS: continue
    ft = junk.features(f["posts"], f["clock"])
    new.append({"term": f["term"], "minute": f["minute"], "y_junk": 0 if i in REAL else 1,
                "features": {k: (round(v, 3) if isinstance(v, float) else v) for k, v in ft.items()}})
j = junk.Judge(None)
p = np.array([j.junk_probability(r["features"]) for r in new])
p = np.where(np.array([r["features"]["clock"] >= 3 for r in new]), np.maximum(p, .99), p)
y = np.array([r["y_junk"] for r in new])
print(f"current model on unseen 18 Dec evening ({len(new)} flags): real kept {int(((p <= .9) & (y == 0)).sum())}/{int((y == 0).sum())}, "
      f"junk hidden {int(((p > .9) & (y == 1)).sum())}/{int((y == 1).sum())}")
# one copy per (minute, clues): a bot burst flags many of its phrases with identical clues
seen, dedup = set(), []
for r in new:
    k = (r["minute"], tuple(sorted(r["features"].items())))
    if k not in seen: seen.add(k); dedup.append(r)
old = json.load(open("junk_labels.json"))["rows"]
rows = old + dedup
X = np.array([junk._x(r["features"]) for r in rows]); Y = np.array([r["y_junk"] for r in rows])
src = np.array([0] * len(old) + [1] * len(dedup))
print(f"training rows: {len(old)} old + {len(dedup)} new (after merging identical burst flags) = {len(rows)}")
for C in (1, 3, 10):
    q = np.zeros(len(Y))
    for i in range(len(Y)):
        m = np.ones(len(Y), bool); m[i] = False
        q[i] = LogisticRegression(C=C, max_iter=5000).fit(X[m], Y[m]).predict_proba(X[i:i + 1])[0, 1]
        if rows[i]["features"]["clock"] >= 3: q[i] = max(q[i], .99)
    for nm, s in (("all", np.ones(len(Y), bool)), ("old", src == 0), ("new", src == 1)):
        print(f"  C={C:<3} leave-one-out, {nm:3}: real kept {int(((q <= .9) & (Y == 0) & s).sum())}/{int(((Y == 0) & s).sum())}, "
              f"junk hidden {int(((q > .9) & (Y == 1) & s).sum())}/{int(((Y == 1) & s).sum())}, "
              f"real with warning {int(((q > .75) & (q <= .9) & (Y == 0) & s).sum())}")
if os.environ.get("SAVE"):
    d = json.load(open("junk_labels.json"))
    d["rows"] = rows
    d["about"] = d["about"].split(" Made by")[0] + f" Plus {len(dedup)} flags from 18 Dec 16:15-23:30 (Top of the Pops chat, the Luigi Mangione sentencing; sunrise-time, repost and weather bots), identical burst flags merged. Made by experiments/junk_v2_test.py and experiments/junk_retrain.py."
    json.dump(d, open("junk_labels.json", "w"), indent=0); print("saved junk_labels.json")
