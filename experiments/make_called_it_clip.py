"""Make data/clips/TEST_called_it.jsonl: a TEST file whose fake trend Peak can call, to check that
the "Called it" panel draws properly.

It is NOT evidence that Peak works: the fake burst is a clean single peak, which is exactly the
shape Peak's forecaster assumes. Never show it to judges as a real call.

Takes the real background posts from TEST_injected_northern_lights.jsonl (dropping that file's
own fake posts, whose authors start did:test:), and injects new fake northern-lights posts whose
rate per minute follows a smooth rise and fall (random Poisson counts around that curve).

Usage: python experiments/make_called_it_clip.py [PEAK_HH:MM] [HEIGHT_PER_MIN] [RISE_STEEPNESS] [FADE_STEEPNESS]"""
import json
import os
import sys
from datetime import datetime, timezone
import numpy as np

SRC = "data/clips/TEST_injected_northern_lights.jsonl"
OUT = os.getenv("CLIP_OUT", "data/clips/TEST_called_it.jsonl")


def main(peak="17:20", height=90.0, steep=0.12, fade=0.35, seed=1):
    g = np.random.default_rng(seed)
    real, fake_texts = [], []
    for line in open(SRC):
        p = json.loads(line)
        (fake_texts if p["did"].startswith("did:test:") else real).append(p if not p["did"].startswith("did:test:") else p["text"])
    day = datetime.fromtimestamp(real[0]["time_us"] / 1e6, timezone.utc)
    h, m = map(int, peak.split(":"))
    t0 = day.replace(hour=h, minute=m, second=0, microsecond=0).timestamp() / 60
    first = real[0]["time_us"] // 60_000_000
    last = real[-1]["time_us"] // 60_000_000
    fake, n = [], 0
    for minute in range(first, last + 1):
        e = np.exp(-(steep if minute + 0.5 <= t0 else fade) * (minute + 0.5 - t0))
        rate = height * 4 * e / (1 + e) ** 2
        for _ in range(g.poisson(rate)):
            us = int((minute * 60 + g.uniform(0, 60)) * 1e6)
            did = f"did:test:called-{n}"
            fake.append({"uri": f"at://{did}/app.bsky.feed.post/x", "did": did, "text": str(g.choice(fake_texts)),
                         "created_at": None, "time_us": us, "labels": []})
            n += 1
    posts = sorted(real + fake, key=lambda p: p["time_us"])
    with open(OUT, "w") as f:
        for p in posts:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    print(f"wrote {OUT}: {len(real)} real posts + {len(fake)} fake (peak {peak}, {height:g}/min, rise {steep:g}, fade {fade:g})")
    for stale in (OUT + ".ff.json",):
        if os.path.exists(stale):
            os.remove(stale)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0] if a else "17:20", float(a[1]) if len(a) > 1 else 90.0, float(a[2]) if len(a) > 2 else 0.12,
         float(a[3]) if len(a) > 3 else 0.35)
