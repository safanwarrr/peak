"""Same labelled test as topics_test.py, scored by Voyage's reranker (a cross-encoder: reads the topic and
the story together and scores relevance 0-1). Free tier: 3 calls a minute, so this paces itself and caches.
Run: .venv/bin/python experiments/rerank_test.py"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import voyageai
import config
from topics_test import STORIES, YES

CACHE = "data/rerank_test_scores.json"
MODEL = "rerank-2.5-lite"


def docs(view, posts):
    if view == "summary":
        return {k: STORIES[k][4] for k in STORIES}
    return {k: STORIES[k][4] + "\n\nPosts:\n" + "\n".join(p.replace("\n", " ")[:200] for p in posts[k][:10]) for k in STORIES}


def main():
    posts = json.load(open("data/topics_test_posts.json"))
    vo = voyageai.Client(api_key=config.VOYAGE_API_KEY, max_retries=3)
    scores = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    for view in ("summary", "summary+posts"):
        d = docs(view, posts)
        keys = list(d)
        for t in YES:
            key = f"{view}|{t}"
            if key in scores:
                continue
            r = vo.rerank(query=t, documents=[d[k] for k in keys], model=MODEL)
            scores[key] = {keys[x.index]: x.relevance_score for x in r.results}
            json.dump(scores, open(CACHE, "w"))
            print(f"scored {key}", flush=True)
            time.sleep(21)   # free tier: 3 calls a minute
    # reversed: ONE call per story (query = the story, documents = every topic), as the free tier needs
    d = docs("summary", posts)
    topics = list(YES)
    for k in STORIES:
        key = f"reversed|{k}"
        if key in scores:
            continue
        r = vo.rerank(query=d[k], documents=topics, model=MODEL)
        scores[key] = {topics[x.index]: x.relevance_score for x in r.results}
        json.dump(scores, open(CACHE, "w"))
        print(f"scored {key}", flush=True)
        time.sleep(21)
    for t in topics:
        scores[f"reversed-view|{t}"] = {k: scores[f"reversed|{k}"][t] for k in STORIES}
    total = sum(len(y) for y in YES.values())
    for view in ("summary", "summary+posts", "reversed-view"):
        print(f"\n== {view} ==")
        for cut in (0.3, 0.4, 0.5, 0.6, 0.7):
            caught = wrong = 0
            misses, wrongs = [], []
            for t, yes in YES.items():
                for k, s in scores[f"{view}|{t}"].items():
                    if s >= cut and k in yes: caught += 1
                    elif k in yes: missed_ = misses.append(f"{t}->{k}({s:.2f})")
                    elif s >= cut: wrong += 1; wrongs.append(f"{t}->{k}({s:.2f})")
            print(f"cut {cut}: caught {caught}/{total}, wrong {wrong} | missed: {', '.join(misses) or '-'} | wrong: {', '.join(wrongs) or '-'}")


if __name__ == "__main__":
    main()
