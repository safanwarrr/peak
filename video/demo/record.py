"""Films the real Peak website while a recorded evening is replayed. Nothing on the page is changed.
Usage: .venv/bin/python video/demo/record.py OUTDIR   (start the replay at about the same time)"""
import asyncio, base64, json, os, subprocess, sys, tempfile, time, urllib.request
import websockets
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
SITE = "https://peak-blush.vercel.app"
chrome = subprocess.Popen(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--headless=new", "--remote-debugging-port=9377",
    f"--user-data-dir={tempfile.mkdtemp()}", "--hide-scrollbars", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
frames, marks, T0 = [], [], time.time()
def mark(name): marks.append((round(time.time() - T0, 2), name)); print(marks[-1], flush=True)

async def main():
    for _ in range(40):
        try: tabs = json.load(urllib.request.urlopen("http://127.0.0.1:9377/json")); break
        except Exception: await asyncio.sleep(.25)
    url = next(t for t in tabs if t["type"] == "page")["webSocketDebuggerUrl"]
    async with websockets.connect(url, max_size=None) as ws:
        n, wait = 0, {}
        async def reader():
            async for m in ws:
                m = json.loads(m)
                if m.get("id") in wait: wait.pop(m["id"]).set_result(m.get("result", {}))
        asyncio.create_task(reader())
        async def call(method, **p):
            nonlocal n; n += 1; f = wait[n] = asyncio.get_running_loop().create_future()
            await ws.send(json.dumps({"id": n, "method": method, "params": p})); return await asyncio.wait_for(f, 20)
        async def js(e): return (await call("Runtime.evaluate", expression=e, returnByValue=True)).get("result", {}).get("value")
        await call("Emulation.setDeviceMetricsOverride", width=540, height=575, deviceScaleFactor=2, mobile=False)
        await call("Page.enable")
        stop = False
        async def film():
            while not stop:
                t = time.time() - T0
                try: r = await call("Page.captureScreenshot", format="jpeg", quality=92)
                except Exception: continue
                if "data" in r:
                    p = f"{OUT}/{len(frames):05d}.jpg"; open(p, "wb").write(base64.b64decode(r["data"])); frames.append((t, p))
                await asyncio.sleep(max(0, 1/20 - (time.time() - T0 - t)))
        async def scroll(sel_js, off, secs=1.2):
            a = await js("scrollY"); b = await js(f"({sel_js}).getBoundingClientRect().top+scrollY-{off}")
            t = time.time()
            while (k := (time.time() - t) / secs) < 1:
                e = k*k*(3-2*k); await js(f"scrollTo(0,{a+(b-a)*e})"); await asyncio.sleep(.03)
            await js(f"scrollTo(0,{b})")
        async def until(e, secs):
            t = time.time()
            while time.time() - t < secs:
                if await js(e): return True
                await asyncio.sleep(.3)
            return False
        await call("Page.navigate", url=SITE + "/?replay=1"); await asyncio.sleep(3)
        film_task = asyncio.create_task(film()); mark("home")
        await until("!document.body.innerText.includes('Offline')&&!document.body.innerText.includes('Connecting')", 40); mark("running")
        await asyncio.sleep(3)
        H = "[...document.querySelectorAll('h2')].find(h=>/Breaking now/i.test(h.textContent))"
        await scroll(H, 90); mark("feed")
        L = "[...document.querySelectorAll('a[href^=\"/t/\"]')].find(a=>/red card|villa|var/i.test(a.querySelector('h3')?.textContent||''))"
        ok = await until(f"!!{L}", 100); mark("story" if ok else "NO STORY")
        await asyncio.sleep(5)
        await scroll(L, 60, .8); await asyncio.sleep(1.5)
        box = json.loads(await js(f"(()=>{{const r=({L}).querySelector('h3').getBoundingClientRect();return JSON.stringify([r.x+r.width/2,r.y+r.height/2])}})()"))
        mark(f"tap {box}")
        for ty in ("mousePressed", "mouseReleased"): await call("Input.dispatchMouseEvent", type=ty, x=box[0], y=box[1], button="left", clickCount=1)
        await until("/normal level/i.test(document.body.innerText)", 15); mark("briefing")
        await asyncio.sleep(9)
        await scroll("[...document.querySelectorAll('main *')].find(e=>e.children.length==0&&/right now/i.test(e.textContent))", 330); mark("stats"); await asyncio.sleep(5)
        await scroll("[...document.querySelectorAll('main *')].find(e=>e.children.length==0&&/covered it yet/i.test(e.textContent))", 60, .6); mark("coverage"); await asyncio.sleep(5)
        mark("end"); stop = True; await film_task
        json.dump({"frames": frames, "marks": marks}, open(f"{OUT}/index.json", "w"))
try: asyncio.run(asyncio.wait_for(main(), 220))
finally: chrome.terminate()
print(len(frames), "frames")
