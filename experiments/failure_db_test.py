"""S1: the database drops out for 60 s in the middle of a replay. Every MongoDB call raises AutoReconnect (what
pymongo raises when Atlas is unreachable) from 30 s to 90 s after start. Expect: no crash, retries logged, the
replay finishes and every minute is saved.
  TELEGRAM_BOT_TOKEN= python experiments/failure_db_test.py data/clips/clip_20261215_1950_charged.jsonl"""
import argparse, asyncio, os, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import AutoReconnect
OUT = {"on": False, "hits": 0}
def broken(name, orig):
    def f(self, *a, **k):
        if OUT["on"] and self.database.name.endswith("_replay"):
            OUT["hits"] += 1
            raise AutoReconnect("simulated: Atlas unreachable")
        return orig(self, *a, **k)
    return f
for n in ("insert_one", "insert_many", "update_one", "update_many", "replace_one", "find", "find_one", "delete_many",
          "find_one_and_update", "find_one_and_delete", "aggregate", "count_documents", "bulk_write", "create_index",
          "create_search_index", "list_search_indexes", "distinct"):
    if hasattr(Collection, n): setattr(Collection, n, broken(n, getattr(Collection, n)))
def outage():
    time.sleep(30); OUT["on"] = True; print(">>> DATABASE DOWN", flush=True)
    time.sleep(60); OUT["on"] = False; print(f">>> DATABASE BACK ({OUT['hits']} calls refused)", flush=True)
threading.Thread(target=outage, daemon=True).start()
import worker
t0 = time.time()
asyncio.run(worker.run(argparse.Namespace(replay=sys.argv[1], speed=30)))
print(f">>> REPLAY FINISHED in {time.time() - t0:.0f}s")
