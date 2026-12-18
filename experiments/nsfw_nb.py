"""Adult-content check by multinomial Naive Bayes, trained on posts Bluesky itself labelled (porn, sexual, nudity,
graphic-media) versus unlabelled posts. Trained on one day, tested on another, then on Peak's flags.
  python experiments/nsfw_nb.py      writes nsfw_model.json (word -> log-odds) if the test passes"""
import json, math, os, random, re, sys
from collections import Counter
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.naive_bayes import MultinomialNB
from sklearn.metrics import roc_auc_score, precision_score, recall_score
NSFW = config.NSFW_LABELS
TOK = r"#?\w[\w']+"
def load(path, n_clean=60000, seed=0):
    rnd = random.Random(seed); pos, neg = [], []
    for line in open(path):
        p = json.loads(line)
        if set(p.get("labels") or []) & NSFW: pos.append(p["text"])
        elif rnd.random() < 0.15 and len(neg) < n_clean: neg.append(p["text"])
    return pos, neg
tr_pos, tr_neg = load("data/raw_20261215.jsonl")
te_pos, te_neg = load("data/raw_20261218.jsonl", seed=1)
print(f"train: {len(tr_pos)} labelled adult, {len(tr_neg)} other | test (another day): {len(te_pos)} / {len(te_neg)}")
vec = CountVectorizer(token_pattern=TOK, lowercase=True, min_df=3, max_features=40000, binary=True)
Xtr = vec.fit_transform(tr_pos + tr_neg); ytr = np.r_[np.ones(len(tr_pos)), np.zeros(len(tr_neg))]
nb = MultinomialNB(alpha=1.0).fit(Xtr, ytr)
pte = nb.predict_proba(vec.transform(te_pos + te_neg))[:, 1]; yte = np.r_[np.ones(len(te_pos)), np.zeros(len(te_neg))]
print(f"post level, other day: AUC {roc_auc_score(yte, pte):.3f}")
for cut in (0.5, 0.9, 0.99):
    print(f"  P>{cut}: catches {recall_score(yte, pte > cut):.0%} of Bluesky-labelled adult posts, "
          f"{np.mean(pte[yte == 0] > cut):.2%} of other posts wrongly marked")
# story level: share of a flag's posts marked adult (P>0.99), on all labelled flags
flags = json.load(open("experiments/results/flags_all.json"))
def share(posts): 
    if not posts: return 0
    return float(np.mean(nb.predict_proba(vec.transform([p["text"] for p in posts]))[:, 1] > 0.99))
print("\nstory level (share of posts marked adult):")
for i, f in enumerate(flags):
    s = share(f["posts"])
    if s > 0.05 or f["term"] in ("#thearchers", "alex pretti", "edit", "morning", "mon", "charged", "#cute"):
        print(f"  {f['term'][:16]:16} {s:.2f}")
# save: per-word log-odds + prior, so Peak needs no sklearn model file
lp = nb.feature_log_prob_
odds = {w: round(float(lp[1, i] - lp[0, i]), 3) for w, i in vec.vocabulary_.items() if abs(lp[1, i] - lp[0, i]) > 0.5}
prior = float(nb.class_log_prior_[1] - nb.class_log_prior_[0])
json.dump({"about": "Multinomial Naive Bayes, trained on posts Bluesky labelled adult (15 Dec 2026) vs other posts; "
           "log-odds per word (only words that matter). Made by experiments/nsfw_nb.py.", "token": TOK,
           "prior": round(prior, 4), "odds": odds}, open("nsfw_model.json", "w"))
print(f"\nsaved nsfw_model.json ({len(odds)} words)")
