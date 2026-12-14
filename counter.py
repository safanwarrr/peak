"""Counts terms per minute (by the post's own timestamp) and keeps recent posts in RAM."""
from collections import Counter, deque
from datetime import datetime, timezone
import config
import tokens


def minute_of(time_us: int) -> datetime:
    s = time_us // 1_000_000
    return datetime.fromtimestamp(s - s % 60, tz=timezone.utc)


class MinuteCounter:
    def __init__(self):
        self.minute = None          # the minute currently being counted
        self.counts = Counter()
        self.n_posts = 0
        self.seen = set()           # (author, term) pairs already counted this minute
        self.recent = deque()       # (time_us, post, terms) for the last POST_BUFFER_MINUTES

    def add(self, post):
        """Add a post. Returns (finished_minute, counts, n_posts) when a minute closes, else None."""
        m = minute_of(post["time_us"])
        closed = None
        if self.minute is None:
            self.minute = m
        elif m > self.minute:
            closed = (self.minute, self.counts, self.n_posts)
            self.minute, self.counts, self.n_posts = m, Counter(), 0
            self.seen = set()
        elif m < self.minute:
            return None  # a late straggler from an already-flushed minute: drop it
        ts = tokens.terms(post["text"])
        if config.ONE_PER_AUTHOR:
            did = post["did"]
            new = [t for t in ts if (did, t) not in self.seen]
            self.seen.update((did, t) for t in new)
            self.counts.update(new)
        else:
            self.counts.update(ts)
        self.n_posts += 1
        self.recent.append((post["time_us"], post, ts))
        cutoff = post["time_us"] - config.POST_BUFFER_MINUTES * 60_000_000
        while self.recent and self.recent[0][0] < cutoff:
            self.recent.popleft()
        return closed
