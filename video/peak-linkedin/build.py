"""Writes the video's scenes. Every number comes from the real 21 Dec 2026 recording (the site's own data)."""
import json, urllib.request
URL = "https://peak-blush.vercel.app/api/trends/6b2ae10516595fa178b50a2b?replay=1"
try:
    series = json.load(urllib.request.urlopen(URL, timeout=15))["trend"]["series"]
    json.dump(series, open("series.json", "w"))
except Exception:
    series = json.load(open("series.json"))
pts = [(p["t"][11:16], p["n"]) for p in series if p["t"][11:16] >= "20:45"]
FONT = """@font-face{font-family:Geist;font-weight:100 900;src:url('assets/fonts/geist.woff2') format('woff2')}
@font-face{font-family:'Geist Mono';font-weight:100 900;src:url('assets/fonts/geist-mono.woff2') format('woff2')}"""
BASE = FONT + """
#root{position:absolute;inset:0;overflow:hidden;font-family:Geist,sans-serif;color:#121210}
#root *{margin:0;padding:0;box-sizing:border-box}
.abs{position:absolute;left:80px;width:920px}
.h{font-weight:800;letter-spacing:-.045em;line-height:1.02;font-size:96px}
.sub{font-size:42px;line-height:1.35;color:#6f6c64;letter-spacing:-.01em}
.sig{color:#ff4a1c}.mono{font-family:'Geist Mono',monospace}
"""
def scene(id, dur, css, html, js):
    open(f"compositions/{id}.html", "w").write(f"""<template>
<style>{BASE}{css}</style>
<div id="root" data-composition-id="{id}" data-width="1080" data-height="1350" data-duration="{dur}">
{html}
</div>
<script>
(() => {{
const tl = gsap.timeline({{ paused: true }});
{js}
window.__timelines = window.__timelines || {{}};
window.__timelines["{id}"] = tl;
}})();
</script>
</template>
""")

# 1. hook
scene("hook", 4.5, """
#hook-time{top:400px;font-size:250px;font-weight:700;letter-spacing:-.07em;line-height:1}
#hook-a{top:320px;font-size:46px;color:#6f6c64}
#hook-b{top:700px}""", """
<p id="hook-a" class="abs">Monday night</p>
<p id="hook-time" class="abs mono">21:24</p>
<h1 id="hook-b" class="abs h"><span class="w">Chelsea</span> <span class="w">v</span> <span class="w">Villa.</span><br><span class="w sig">Red</span> <span class="w sig">card.</span></h1>""", """
tl.fromTo("#hook-time",{scale:1.12,transformOrigin:"0% 50%"},{scale:1,duration:.7,ease:"expo.out"},0);
tl.fromTo("#hook-b .w",{opacity:0,filter:"blur(8px)"},{opacity:1,filter:"blur(0px)",duration:.16,stagger:.09},.9);
tl.to("#hook-a,#hook-time,#hook-b",{y:-90,opacity:0,duration:.3,ease:"power3.in"},4.15);""")

# 2. the real chart
X0, STEP, BW, BASEY, HMAX = 80, 17.1, 11, 1130, 500
top = max(n for _, n in pts)
bars, i24, i27 = "", 0, 0
for i, (t, n) in enumerate(pts):
    if t == "21:24": i24 = i
    if t == "21:27": i27 = i
    h = max(4, n / top * HMAX)
    bars += f'<rect class="b" x="{X0+i*STEP:.1f}" y="{BASEY-h:.1f}" width="{BW}" height="{h:.1f}" rx="3" fill="{"#ff4a1c" if t >= "21:24" else "#c9c2b2"}"/>'
x24, x27 = X0 + i24*STEP + BW/2, X0 + i27*STEP + BW/2
h24 = BASEY - pts[i24][1] / top * HMAX
scene("chart", 9.5, f"""
#chart-h{{top:150px}}
#chart-clock{{top:400px;font-size:84px;font-weight:600;letter-spacing:-.05em}}
#chart-svg{{position:absolute;left:0;top:0}}
#chart-ax{{top:1150px;display:flex;justify-content:space-between;font-size:30px;color:#6f6c64}}
#chart-spot{{position:absolute;right:{1080-x24+26:.0f}px;top:640px;text-align:right;width:560px}}
#chart-spot b{{display:block;font-size:52px;letter-spacing:-.035em;line-height:1.1}}
#chart-spot span{{display:block;font-size:34px;color:#6f6c64;margin-top:10px;line-height:1.3}}
#chart-line{{position:absolute;left:{x24-1.5:.1f}px;top:640px;width:3px;height:{h24-648:.0f}px;background:#121210}}
#chart-peak{{position:absolute;right:80px;top:540px;font-size:34px;font-weight:600;width:420px;text-align:right}}
""", f"""
<h1 id="chart-h" class="abs h">Bluesky starts<br>arguing.</h1>
<p id="chart-clock" class="abs mono">20:45</p>
<svg id="chart-svg" width="1080" height="1350" viewBox="0 0 1080 1350">{bars}</svg>
<div id="chart-line"></div>
<p id="chart-spot"><b>Peak spots it: 21:24</b><span>35 posts a minute.<br>Normally about 7.</span></p>
<p id="chart-peak">Busiest: 21:27</p>
<p id="chart-ax" class="abs mono"><span>20:45</span><span style="font-family:Geist">posts per minute</span><span>21:38</span></p>""", f"""
const times={json.dumps([t for t,_ in pts])}, bars=gsap.utils.toArray("#chart-svg .b"), clock=document.querySelector("#chart-clock");
const p={{i:0}};
const draw=()=>{{const k=Math.floor(p.i);bars.forEach((b,i)=>{{b.style.opacity=i<=k?1:0;}});clock.textContent=times[Math.min(k,times.length-1)];}};
draw();
tl.fromTo("#chart-h,#chart-clock,#chart-ax",{{opacity:0,filter:"blur(8px)"}},{{opacity:1,filter:"blur(0px)",duration:.25,stagger:.06}},0);
tl.to(p,{{i:{i24}.01,duration:2.6,ease:"none",onUpdate:draw}},.3);
tl.fromTo("#chart-line",{{scaleY:0,transformOrigin:"50% 100%"}},{{scaleY:1,duration:.35,ease:"expo.out"}},2.95);
tl.fromTo("#chart-spot",{{opacity:0,x:30}},{{opacity:1,x:0,duration:.4,ease:"power4.out"}},3.05);
tl.to(p,{{i:{i27}.01,duration:.9,ease:"none",onUpdate:draw}},5.6);
tl.fromTo("#chart-peak",{{opacity:0}},{{opacity:1,duration:.2}},6.5);
tl.to(p,{{i:{len(pts)-1}.01,duration:1.2,ease:"none",onUpdate:draw}},7.0);
tl.to("#root > *",{{opacity:0,filter:"blur(10px)",duration:.25}},9.2);""")

# 3. the real alert (its exact wording)
scene("alert", 6.5, """
#alert-h{top:150px}
#alert-phone{position:absolute;left:80px;top:420px;width:920px;height:1100px;border-radius:80px;background:#121210;padding:22px}
#alert-screen{width:100%;height:100%;border-radius:60px;background:#dfe6ea;padding:40px 34px;overflow:hidden}
#alert-bar{font-size:32px;font-weight:700;padding:0 6px 26px;display:flex;justify-content:space-between}
#alert-bar span{font-weight:400;color:#5b6a73}
#alert-msg{background:#fff;border-radius:30px;padding:32px 34px;font-size:35px;line-height:1.36;letter-spacing:-.012em}
#alert-msg p+p{margin-top:20px}
.btn{background:#fff;border-radius:20px;text-align:center;font-size:32px;font-weight:600;padding:22px 0;color:#2f6fed}
#alert-open{margin-top:14px}#alert-row{display:flex;gap:14px;margin-top:14px}#alert-row .btn{flex:1}""", """
<h1 id="alert-h" class="abs h">Your phone<br><span class="sig">buzzes.</span></h1>
<div id="alert-phone" data-layout-allow-overflow><div id="alert-screen">
<p id="alert-bar">Peak<span>Telegram bot</span></p>
<div id="alert-msg">
<p>▶️ <b>REPLAY</b> (a recorded day, not live news)</p>
<p>🔴 <b>RISING NOW</b> · SPORTS</p>
<p><b>Red Card Controversy</b><br>Fans debate whether recent Aston Villa tackles deserve straight red cards or just yellows</p>
<p>Spotted by Peak at 21:24. None of the 18 news outlets Peak watches (Reuters, AP, the Guardian…) has posted it yet.</p></div>
<div id="alert-open" class="btn">Open briefing →</div>
<div id="alert-row"><div class="btn">👍 Useful</div><div class="btn">🚫 Not a story</div></div>
</div></div>""", """
tl.fromTo("#alert-phone",{y:950},{y:0,duration:.7,ease:"expo.out"},0);
tl.fromTo("#alert-h",{opacity:0,filter:"blur(8px)"},{opacity:1,filter:"blur(0px)",duration:.2},.25);
tl.fromTo("#alert-msg,#alert-open,#alert-row",{opacity:0,scale:.92,transformOrigin:"0% 0%"},{opacity:1,scale:1,duration:.35,ease:"power4.out",stagger:.05},.9);
tl.to("#alert-phone",{keyframes:{x:[0,-9,9,-7,7,-4,4,0]},duration:.45,ease:"none"},.9);
tl.to("#alert-open",{scale:.95,transformOrigin:"50% 50%",backgroundColor:"#e1eafc",duration:.12,yoyo:true,repeat:1},5.8);
tl.to("#root > *",{opacity:0,duration:.2},6.25);""")

# 4. the real briefing page
scene("briefing", 7, """
#briefing-h{top:142px;font-size:84px}
#briefing-win{position:absolute;left:60px;top:366px;width:960px;height:924px;border-radius:44px;overflow:hidden;border:2px solid #e3ddd0;background:#f4f1ea;box-shadow:0 30px 80px rgb(18 18 16/.12)}
#briefing-img{position:absolute;left:0;top:14px;width:956px}""", """
<h1 id="briefing-h" class="abs h">Tap it for<br>the full picture.</h1>
<div id="briefing-win" data-layout-allow-overflow><img id="briefing-img" src="assets/briefing.png" alt="Peak briefing page"></div>""", """
tl.fromTo("#briefing-win",{scale:.86,opacity:0},{scale:1,opacity:1,duration:.5,ease:"expo.out"},0);
tl.fromTo("#briefing-h",{opacity:0,filter:"blur(8px)"},{opacity:1,filter:"blur(0px)",duration:.2},.15);
tl.to("#briefing-img",{y:-500,duration:1.1,ease:"power2.inOut"},2.7);
tl.to("#root > *",{opacity:0,filter:"blur(10px)",duration:.25},6.7);""")

# 5. who has covered it
scene("coverage", 5, """
#coverage-h{top:230px}
#coverage-win{position:absolute;left:60px;top:520px;width:960px;height:474px;border-radius:44px;overflow:hidden;border:2px solid #e3ddd0;background:#f4f1ea;box-shadow:0 30px 80px rgb(18 18 16/.12)}
#coverage-img{position:absolute;left:0;top:0;width:956px}""", """
<h1 id="coverage-h" class="abs h">See which outlets<br>have it already.</h1>
<div id="coverage-win"><img id="coverage-img" src="assets/coverage.png" alt="Who's covered it yet"></div>""", """
tl.fromTo("#coverage-win",{y:260,opacity:0},{y:0,opacity:1,duration:.55,ease:"expo.out"},0);
tl.fromTo("#coverage-h",{opacity:0,filter:"blur(8px)"},{opacity:1,filter:"blur(0px)",duration:.2},.15);
tl.to("#root > *",{opacity:0,duration:.25},4.7);""")

# 6. end card
scene("end", 5.5, """
#end-logo{top:380px;font-size:270px;font-weight:800;letter-spacing:-.07em;line-height:1}
#end-line{top:700px;font-size:76px}
#end-sub{top:920px}""", """
<p id="end-logo" class="abs"><span id="end-word" style="display:inline-block">Peak</span><span id="end-dot" class="sig" style="display:inline-block">.</span></p>
<h1 id="end-line" class="abs h">Know what's breaking<br>before it peaks.</h1>
<p id="end-sub" class="abs sub">Reads every English post on Bluesky.<br>Made for journalists.</p>""", """
tl.fromTo("#end-word",{clipPath:"inset(-10% 100% -20% 0%)"},{clipPath:"inset(-10% -5% -20% 0%)",duration:.5,ease:"power4.out"},.1);
tl.fromTo("#end-dot",{y:-420,opacity:0},{y:0,opacity:1,duration:.5,ease:"bounce.out"},.45);
tl.fromTo("#end-line",{opacity:0,filter:"blur(8px)"},{opacity:1,filter:"blur(0px)",duration:.2},1.2);
tl.fromTo("#end-sub",{opacity:0},{opacity:1,duration:.3},1.9);""")

S = [("hook",4.5),("chart",9.5),("alert",6.5),("briefing",7),("coverage",5),("end",5.5)]
t, hosts, at = 0, "", {}
for i,(id,d) in enumerate(S):
    at[id]=t
    hosts += f'<div id="{id}" data-composition-id="{id}" data-composition-src="compositions/{id}.html" data-start="{t}" data-duration="{d}" data-track-index="1" data-track-kind="graphics" data-width="1080" data-height="1350"></div>\n'
    t += d
snd = [("whoosh-short",at["chart"]-.25,.35,.57),("pop",at["chart"]+3.0,.7,.72),("whoosh-short",at["alert"]-.05,.35,.57),("notification",at["alert"]+.9,.9,2.45),
       ("click",at["alert"]+5.85,.8,.36),("whoosh-short",at["coverage"]-.05,.35,.57),("impact-bass-1",at["end"]+.6,.6,2.1)]
aud = "".join(f'<audio id="s{i}" class="clip" src="assets/sfx/{f}.mp3" data-start="{a:.2f}" data-duration="{d}" data-volume="{v}" data-track-index="{5+i%2}"></audio>\n' for i,(f,a,v,d) in enumerate(snd))
open("index.html","w").write(f"""<!doctype html>
<html lang="en"><head><meta charset="UTF-8"><title>Peak</title>
<meta name="viewport" content="width=1080, height=1350">
<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
<style>{FONT}
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{width:1080px;height:1350px;overflow:hidden;background:#f4f1ea}}
#root{{position:relative;width:1080px;height:1350px;background:#f4f1ea}}
#tag{{position:absolute;left:80px;top:64px;font:500 30px Geist,sans-serif;color:#6f6c64;z-index:20}}</style></head>
<body><div id="root" data-composition-id="main" data-start="0" data-duration="{t}" data-width="1080" data-height="1350">
{hosts}<p id="tag" class="clip" data-start="{at['chart']}" data-duration="{at['end']-at['chart']}" data-track-index="2">Replay of real posts recorded on 21 Dec 2026</p>
{aud}</div>
<script>window.__timelines=window.__timelines||{{}};window.__timelines["main"]=gsap.timeline({{paused:true}});</script>
</body></html>""")
print("length", t)
