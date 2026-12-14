"""Appends every English post to data/raw_YYYYMMDD.jsonl (our offline backup for replay)."""
import json
import os
from datetime import datetime, timezone
import config


class RawLog:
    def __init__(self):
        os.makedirs(config.DATA_DIR, exist_ok=True)
        self.day, self.f = None, None

    def write(self, post):
        day = datetime.now(timezone.utc).strftime("%Y%m%d")
        if day != self.day:
            if self.f:
                self.f.close()
            self.day = day
            self.f = open(os.path.join(config.DATA_DIR, f"raw_{day}.jsonl"), "a", buffering=1 << 16)
        self.f.write(json.dumps(post, ensure_ascii=False) + "\n")

    def flush(self):
        if self.f:
            self.f.flush()
