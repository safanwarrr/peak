"""Entry point for Streamlit Community Cloud: runs the same page as dashboard.py.
It lives in its own folder so the cloud installs only cloud/requirements.txt (no AI or firehose
libraries). The database address comes from the app's Secrets (MONGODB_URI, MONGODB_DB)."""
import os
import runpy
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
runpy.run_path(os.path.join(ROOT, "dashboard.py"), run_name="__main__")
