"""Failure test: Voyage becomes unreachable for good, and Atlas has no room for the backup model's index.
Stories must still go up. Runs worker.py on a replay (replay database only) with Voyage's calls failing."""
import runpy, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import voyageai, embed
class APIConnectionError(Exception): pass
def dead(self, *a, **k): raise APIConnectionError("test: no internet")
voyageai.Client.embed = dead
_init = embed.Embedder.__init__
embed.Embedder.__init__ = lambda self, cache=None: _init(self, None)   # no cached vectors, so Voyage is really needed
sys.argv = ["worker.py", "--replay", "data/clips/clip_20261215_1950_charged.jsonl", "--speed", "0"]
runpy.run_path("worker.py", run_name="__main__")
