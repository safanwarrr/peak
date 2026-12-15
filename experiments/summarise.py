"""Re-print a saved bench result: python experiments/summarise.py NAME [tune|check]"""
import os, pickle, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bench import summary, OUT, true_peak, PRE
name, which = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "tune")
res = pickle.load(open(os.path.join(OUT, f"{name}_{which}.pkl"), "rb"))
for r in res:
    r.setdefault("true_peak", None)
print(f"[{name} / {which}] " + summary(res))
