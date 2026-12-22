"""Cuts the recording from record.py into the demo video: real footage, trimmed, with a caption strip on top.
Usage: .venv/bin/python video/demo/edit.py RECORDING_DIR"""
import base64, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
R = sys.argv[1]; HERE = os.path.dirname(os.path.abspath(__file__)); W = R + "/edit"; os.makedirs(W, exist_ok=True)
FR = json.load(open(R + "/index.json"))["frames"]
CH = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
font = base64.b64encode(open(HERE + "/../peak-linkedin/assets/fonts/geist.woff2", "rb").read()).decode()
NOTE = "Screen recording. Real posts from 21 Dec 2026, replayed at 12× speed"
# start, end (seconds in the recording), speed, caption, note, (tap x, y) or None
SEG = [
    (14.6, 18.2, 1, "Peak reads every English post on Bluesky.", NOTE, None),
    (19.2, 51.6, 8, "It waits for a story to take off.", "Screen recording. Real posts from 21 Dec 2026. Waiting sped up", None),
    (51.7, 58.7, 1, "Red card. Peak spots it, and AI explains it in one line.", NOTE, None),
    (58.7, 59.2, 1, "Tap it for the briefing.", NOTE, (540, 274)),
    (62.0, 67.0, 1, "Tap it for the briefing.", NOTE, None),
    (70.4, 76.2, 1, "Is it still growing? Yes: 7× normal.", NOTE, None),
    (77.4, 82.0, 1, "Which big news outlets have posted it? None yet.", NOTE, None),
]
def shot(name, html, w, h):
    open(f"{W}/{name}.html", "w").write(f"<style>@font-face{{font-family:G;font-weight:100 900;src:url(data:font/woff2;base64,{font})}}*{{margin:0;box-sizing:border-box}}body{{font-family:G;width:{w}px;height:{h}px;overflow:hidden}}</style>{html}")
    subprocess.run([CH, "--headless=new", f"--user-data-dir={W}/p-{name}", "--hide-scrollbars", "--default-background-color=00000000", f"--window-size={w},{max(h,600)}", f"--screenshot={W}/{name}.png", f"file://{W}/{name}.html"], capture_output=True, timeout=40)
def make(i):
    a, b, sp, cap, note, tap = SEG[i]
    shot(f"c{i}", f'<div style="height:200px;background:#121210;color:#fff;padding:0 54px;display:flex;flex-direction:column;justify-content:center"><div style="font-size:{46 if len(cap) < 46 else 38}px;font-weight:750;letter-spacing:-.03em;white-space:nowrap">{cap}</div><div style="font-size:25px;color:#b9b4a8;margin-top:12px">{note}</div></div>', 1080, 200)
    fs = [f for f in FR if a <= f[0] <= b]
    with open(f"{W}/l{i}.txt", "w") as o:
        for f, g in zip(fs, fs[1:] + [[b, ""]]): o.write(f"file '{f[1]}'\nduration {max(.001, (g[0]-f[0])/sp):.4f}\n")
        o.write(f"file '{fs[-1][1]}'\n")
    v = "[0:v]fps=30,scale=1080:1150:in_range=pc:in_color_matrix=bt601,format=rgb24,setsar=1"
    if i == 6: v += ",drawbox=x=0:y=640:w=1080:h=510:color=0xf4f1ea:t=fill,drawbox=x=0:y=0:w=1080:h=70:color=0xf4f1ea:t=fill"   # leaves out strangers' posts and names
    v += ",pad=1080:1350:0:200[p];[1:v]crop=1080:200:0:0[c];[p][c]overlay=0:0:format=rgb[o]"
    out = "[o]"; ins = ["-loop", "1", "-i", f"{W}/c{i}.png"]
    if tap:
        shot("tap", '<div style="width:120px;height:120px;border-radius:50%;background:rgba(18,18,16,.28);border:5px solid rgba(18,18,16,.7)"></div>', 120, 120)
        ins += ["-loop", "1", "-i", f"{W}/tap.png"]
        v += f";[2:v]crop=120:120:0:0[t];[o][t]overlay={tap[0]-60}:{tap[1]+200-60}:format=rgb[q]"; out = "[q]"
    v += f";{out}scale=out_range=tv:out_color_matrix=bt709,format=yuv420p[z]"; out = "[z]"
    dur = (b - a) / sp
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{W}/l{i}.txt", *ins, "-filter_complex", v, "-map", out,
                    "-t", f"{dur:.3f}", "-r", "30", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", f"{W}/s{i}.mp4"], check=True)
with ThreadPoolExecutor(3) as ex: list(ex.map(make, range(len(SEG))))
subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "32.5", "-i", HERE + "/../peak-linkedin/peak-linkedin.mp4", "-an", "-t", "4.5", "-r", "30", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", f"{W}/s{len(SEG)}.mp4"], check=True)
n = len(SEG) + 1
subprocess.run(["ffmpeg", "-v", "error", "-y", *sum([["-i", f"{W}/s{i}.mp4"] for i in range(n)], []), "-filter_complex",
    "".join(f"[{i}:v]setsar=1,format=yuv420p[v{i}];" for i in range(n)) + "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1[o]", "-map", "[o]", "-c:v", "libx264", "-crf", "18", "-movflags", "+faststart", HERE + "/peak-demo.mp4"], check=True)
