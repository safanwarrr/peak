"""Does a journalist's topic catch the right stories? Real posts from the recorded days, 8 stories x 12 topics,
each pair labelled by hand (yes / no). Prints how each matching rule does. Run: .venv/bin/python experiments/topics_test.py"""
import json, os, sys
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import tokens
from db import get_db
from embed import Embedder
from beats import Beats, unit

D = "data/"
STORIES = {   # term, file, start, end (UTC), a plain summary like Peak's one-line explanation
    "archers": ("#thearchers", D + "backfill_20261214_1630_0509.jsonl", "2026-12-14 18:55", "2026-12-14 19:10",
                "The Archers: listeners discuss plot twists in the long-running BBC radio drama"),
    "spurs": ("kudus", D + "backfill_20261214_1630_0509.jsonl", "2026-12-14 20:15", "2026-12-14 20:30",
              "Tottenham match: fans react to Kudus and Spurs in the Premier League game"),
    "hockey": ("larkin", D + "backfill_20261214_1630_0509.jsonl", "2026-12-15 01:05", "2026-12-15 01:15",
               "Red Wings game: Dylan Larkin scores as fans react to the NHL hockey match"),
    "nfl": ("travis hunter", D + "backfill_20261214_1630_0509.jsonl", "2026-12-15 03:35", "2026-12-15 03:50",
            "Travis Hunter: NFL fans react to the Jaguars player's game"),
    "nba": ("celtics", D + "backfill_20261214_1630_0509.jsonl", "2026-12-15 02:55", "2026-12-15 03:05",
            "Celtics game: NBA basketball fans react to the match"),
    "tornado": ("tornado warning", D + "backfill_20261214_1630_0509.jsonl", "2026-12-14 17:40", "2026-12-14 17:50",
                "Tornado warning issued as severe storms hit parts of the US"),
    "aurora": ("northern lights", D + "clips/SIMULATED_northern_lights.jsonl", None, None,
               "Northern lights: people across the UK share photos of the aurora"),
    "oilers": ("mcdavid", D + "backfill_20261214_1630_0509.jsonl", "2026-12-15 00:45", "2026-12-15 00:55",
               "Oilers game: Connor McDavid and the NHL hockey match"),
}
YES = {   # topic -> stories it should catch; every other story is a "no"
    "radio dramas and soaps": {"archers"}, "The Archers": {"archers"}, "BBC": {"archers"},
    "Premier League": {"spurs"}, "football": {"spurs"}, "Tottenham Hotspur": {"spurs"},
    "ice hockey": {"hockey", "oilers"}, "NHL": {"hockey", "oilers"},
    "American football": {"nfl"}, "basketball": {"nba"}, "US sport": {"hockey", "oilers", "nfl", "nba"},
    "extreme weather": {"tornado"}, "space and astronomy": {"aurora"}, "UK politics": set(),
}


def posts_for(term, path, start, end, n=40):
    t0 = datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp() * 1e6 if start else 0
    t1 = datetime.fromisoformat(end).replace(tzinfo=timezone.utc).timestamp() * 1e6 if end else 1e30
    out = []
    for line in open(path):
        p = json.loads(line)
        if t0 <= p["time_us"] <= t1 and term in tokens.terms(p["text"]):
            out.append(p["text"])
            if len(out) >= n:
                break
    return out


def main():
    emb = Embedder(cache=get_db().emb_cache)
    b = Beats(emb)
    A = b.anchors()
    cache = "data/topics_test_posts.json"
    posts = json.load(open(cache)) if os.path.exists(cache) else {}
    for k, (term, path, s, e, _) in STORIES.items():
        if k not in posts:
            posts[k] = posts_for(term, path, s, e)
            json.dump(posts, open(cache, "w"))
    pv = {k: unit(np.mean(emb.embed(v), axis=0)) for k, v in posts.items()}
    sv = {k: unit(emb.embed([STORIES[k][4]])[0]) for k in STORIES}
    tv = {t: unit(b.vector(t)) for t in YES}
    for k in STORIES:
        print(f"{k:8} {len(posts[k])} posts")

    def rule_anchor(vecs, t, k):   # today's rule: closer to the topic than to every general category
        return any(float(tv[t] @ v[k]) >= float((A @ v[k]).max()) for v in vecs)

    def rule_rank(vecs, t, k, z=1.0):   # unusually close compared with the topic's similarity to other stories
        for v in vecs:
            others = np.array([float(tv[t] @ v[o]) for o in STORIES if o != k])
            if float(tv[t] @ v[k]) >= others.mean() + z * others.std():
                return True
        return False

    def rule_margin(vecs, t, k, m):   # within m of the closest general category
        return any(float(tv[t] @ v[k]) >= float((A @ v[k]).max()) - m for v in vecs)

    def rule_blend(t, k, w=0.5, m=0.0):   # one score from both: w x summary + (1-w) x posts
        s = w * float(tv[t] @ sv[k]) + (1 - w) * float(tv[t] @ pv[k])
        r = w * float((A @ sv[k]).max()) + (1 - w) * float((A @ pv[k]).max())
        return s >= r - m

    def rule_own(t, k, w=0.7, m=0.0):   # blend, but the topic doesn't compete with its own closest category
        own = int(np.argmax(A @ tv[t]))
        R = np.delete(A, own, axis=0)
        s = w * float(tv[t] @ sv[k]) + (1 - w) * float(tv[t] @ pv[k])
        r = w * float((R @ sv[k]).max()) + (1 - w) * float((R @ pv[k]).max())
        return s >= r - m

    from beats import CATEGORIES
    keep = [i for i, n in enumerate(CATEGORIES) if n not in ("meme", "other")]

    def rule_real(t, k, w=0.7, m=0.0):   # blend, rivals = only real subjects (not "memes" / "everyday chat")
        R = A[keep]
        s = w * float(tv[t] @ sv[k]) + (1 - w) * float(tv[t] @ pv[k])
        r = w * float((R @ sv[k]).max()) + (1 - w) * float((R @ pv[k]).max())
        return s >= r - m

    rules = {
        **{f"blend w={w}, real-subject rivals only, margin {m}": (lambda w, m: lambda t, k: rule_real(t, k, w, m))(w, m)
           for w in (0.5, 0.7) for m in (0.0, 0.02)},
        **{f"blend w={w}, not vs own category, margin {m}": (lambda w, m: lambda t, k: rule_own(t, k, w, m))(w, m)
           for w in (0.5, 0.7) for m in (0.0, 0.02)},
        **{f"summary within {m} of categories": (lambda m: lambda t, k: rule_margin([sv], t, k, m))(m) for m in (0.02, 0.04, 0.06)},
        **{f"blend w={w} margin {m}": (lambda w, m: lambda t, k: rule_blend(t, k, w, m))(w, m)
           for w in (0.5, 0.7) for m in (0.0, 0.02, 0.04)},
        "posts vs categories (today)": lambda t, k: rule_anchor([pv], t, k),
        "posts or summary vs categories": lambda t, k: rule_anchor([pv, sv], t, k),
        "summary vs categories": lambda t, k: rule_anchor([sv], t, k),
        "posts or summary, unusually close": lambda t, k: rule_rank([pv, sv], t, k, 1.5),
        "either rule": lambda t, k: rule_anchor([pv, sv], t, k) or rule_rank([pv, sv], t, k, 1.5),
    }
    for name, rule in rules.items():
        caught = missed = wrong = 0
        misses, wrongs = [], []
        for t, yes in YES.items():
            for k in STORIES:
                hit = rule(t, k)
                if k in yes and hit: caught += 1
                elif k in yes: missed += 1; misses.append(f"{t}->{k}")
                elif hit: wrong += 1; wrongs.append(f"{t}->{k}")
        total = sum(len(y) for y in YES.values())
        print(f"\n{name}: caught {caught}/{total}, wrong alerts {wrong}")
        print("   missed:", ", ".join(misses) or "-"); print("   wrong: ", ", ".join(wrongs) or "-")


if __name__ == "__main__":
    main()
