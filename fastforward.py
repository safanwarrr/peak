"""Find where the action starts in a replay file, so replays can race through the quiet part.

Runs the same counting and spike rules as the worker, but in memory only (no database,
no AI), and remembers the answer next to the file so the second run is instant."""
import json
import os
import sys
import config
from counter import MinuteCounter
from detector import SpikeDetector


def first_flag_us(path):
    """Time (microseconds) of the first minute the worker would flag a trend, or None."""
    return scan(path)["first_flag_us"]


def scan(path):
    """Where the first spike is flagged, when its word first showed up in "Rising right now"
    (within RISING_LEAD_MAX_MIN before the flag), and its busiest minute in the next 90
    minutes. Used only to pace the replay, never by the forecaster."""
    cache = path + ".ff.json"
    st = os.stat(path)
    key = {"size": st.st_size, "mtime": int(st.st_mtime), "v": 3}
    if os.path.exists(cache):
        saved = json.load(open(cache))
        if saved.get("key") == key:
            return saved
    counter, detector = MinuteCounter(), SpikeDetector()
    flag_us = peak_us = term = rising_us = None
    best = -1
    seen_rising = {}   # word -> minutes (us) it was in the Rising list
    with open(path) as f:
        for line in f:
            post = json.loads(line)
            closed = counter.add(post)
            if not closed:
                continue
            minute_us = int(closed[0].timestamp() * 1e6)
            if term is None:
                flags, top = detector.update(closed[1])
                for _, t, _, _ in top:
                    seen_rising.setdefault(t, []).append(minute_us)
                if flags:
                    flag_us, term = minute_us, flags[0]["term"]
                    window = flag_us - config.RISING_LEAD_MAX_MIN * 60_000_000
                    rising_us = min((m for f in flags for m in seen_rising.get(f["term"], []) if m >= window),
                                    default=flag_us)
            if term is not None:
                if minute_us > flag_us + 90 * 60_000_000:
                    break
                if closed[1].get(term, 0) > best:
                    best, peak_us = closed[1].get(term, 0), minute_us
    out = {"key": key, "first_flag_us": flag_us, "rising_us": rising_us, "peak_us": peak_us, "term": term}
    json.dump(out, open(cache, "w"))
    return out


if __name__ == "__main__":
    import time
    from datetime import datetime, timezone
    t = time.time()
    r = scan(sys.argv[1])
    show = lambda us: datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%H:%M") if us else None
    print(f"first spike: {r['term']!r} in Rising from {show(r['rising_us'])}, flagged {show(r['first_flag_us'])}, "
          f"busiest at {show(r['peak_us'])} ({time.time() - t:.1f}s)")
