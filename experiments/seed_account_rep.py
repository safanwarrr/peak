"""Seed account reputations from the 163 hand-labelled flags (junk_labels.json + the flag dumps with their posts),
so Peak starts out knowing the bot accounts it has already seen (arXiv paper bots, weather and sunrise bots...).
Safe to run once; RESET=1 clears the collection first."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import junk
from db import get_db
db = get_db()
if os.environ.get("RESET"): db.account_rep.delete_many({})
posts = {}
for f in json.load(open("experiments/results/flags_all.json")) + json.load(open("experiments/results/flags_raw_20261218_full.json")):
    posts[(f["term"], f["minute"])] = f["posts"]
n = 0
for r in json.load(open("junk_labels.json"))["rows"]:
    ps = posts.get((r["term"], r["minute"]))
    if ps: junk.learn_accounts(db, [p["did"] for p in ps], r["y_junk"] == 1); n += 1
bots = sum(1 for d in db.account_rep.find() if (d.get("junk", 0) + junk.REP_A) / (d.get("junk", 0) + d.get("real", 0) + junk.REP_A + junk.REP_B) > .5)
print(f"seeded from {n} labelled flags: {db.account_rep.count_documents({})} accounts, {bots} now count as bots")
