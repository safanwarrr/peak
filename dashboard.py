"""Peak dashboard: reads from MongoDB only. Run with: streamlit run dashboard.py
The page is drawn as hand-made HTML and SVG (inside Streamlit) for a clean, demo-ready look."""
from datetime import datetime, timedelta, timezone
import base64
from html import escape
from zoneinfo import ZoneInfo
import numpy as np
import streamlit as st
import config
from db import get_db
from forecast import rate

LONDON = ZoneInfo("Europe/London")
STATUS_COLOURS = {"Rising": "#34d399", "Peaking": "#fbbf24", "Fading": "#818cf8", "Resolved": "#94a3b8"}
CHART_MIN = 90  # minutes of history shown on trend charts

st.set_page_config(page_title="Peak · live trend radar", page_icon="📈", layout="wide",
                   initial_sidebar_state="collapsed")

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;700&display=swap');
:root { --bg:#070b14; --card:#0f1522; --card2:#131b2c; --line:#1e2840; --text:#e8ecf5; --muted:#8a94ad;
        --dim:#5b6580; --orange:#ff8a5c; --blue:#7c9cff; --green:#34d399; --amber:#fbbf24; --red:#f87171; }
html, body, [data-testid="stAppViewContainer"], .stApp { background: var(--bg) !important; }
.stApp { background: radial-gradient(1200px 500px at 15% -10%, #1a2550 0%, transparent 60%),
                     radial-gradient(900px 400px at 95% 0%, #3a1d3f55 0%, transparent 60%), var(--bg) !important; }
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"], footer,
[data-testid="stStatusWidget"] { display: none !important; }
.block-container { padding: 2.2rem 2.5rem 3rem !important; max-width: 1320px !important; }
* { font-family: 'Inter', system-ui, sans-serif; }
.mono { font-family: 'JetBrains Mono', ui-monospace, monospace; }

.hero { display:flex; align-items:flex-end; justify-content:space-between; margin-bottom: 22px; }
.brand { font-size: 44px; font-weight: 800; letter-spacing: -1.5px; line-height: 1;
         background: linear-gradient(90deg, #fff 0%, #c7d2fe 45%, #ff8a5c 100%);
         -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
.tagline { color: var(--muted); font-size: 15px; margin-top: 8px; }
.pill { display:inline-flex; align-items:center; gap:8px; padding: 7px 14px; border-radius: 999px;
        font-size: 12px; font-weight: 700; letter-spacing: 1.2px; border:1px solid; }
.dot { width:8px; height:8px; border-radius:50%; background: currentColor; box-shadow: 0 0 10px currentColor;
       animation: pulse 1.6s ease-in-out infinite; }
@keyframes pulse { 0%,100% { opacity:1 } 50% { opacity:.35 } }

.stats { display:grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 18px; }
.stat { background: linear-gradient(180deg, var(--card2), var(--card)); border:1px solid var(--line);
        border-radius: 16px; padding: 16px 18px; }
.stat .k { color: var(--muted); font-size: 11px; font-weight:600; letter-spacing: 1.3px; text-transform: uppercase; }
.stat .v { font-size: 30px; font-weight: 700; margin-top: 6px; color: var(--text); }
.stat .s { color: var(--dim); font-size: 12px; margin-top: 2px; }

.warm { background: var(--card); border:1px solid var(--line); border-radius: 14px; padding: 14px 18px; margin-bottom: 18px; }
.warm .row { display:flex; justify-content:space-between; color: var(--muted); font-size: 13px; margin-bottom: 9px; }
.bar { height: 6px; border-radius: 6px; background: #1b2338; overflow:hidden; }
.bar > div { height:100%; border-radius: 6px; background: linear-gradient(90deg, var(--blue), var(--orange)); }

.section { display:flex; align-items:baseline; gap: 12px; margin: 26px 0 12px; }
.section h2 { font-size: 20px !important; font-weight: 700 !important; color: var(--text) !important; margin:0 !important; padding:0 !important; }
.section .hint { color: var(--dim); font-size: 13px; }

.grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(360px, 1fr)); gap: 16px; }
.card { background: linear-gradient(180deg, var(--card2), var(--card)); border:1px solid var(--line);
        border-radius: 18px; padding: 18px 18px 16px; position: relative; overflow:hidden; }
.card.resolved { opacity: .78; }
.card .top { display:flex; justify-content:space-between; align-items:center; gap:10px; }
.chip { color: var(--muted); font-size: 11px; font-weight:600; letter-spacing:1px; text-transform: uppercase; }
.badge { font-size: 11px; font-weight: 700; padding: 4px 10px; border-radius: 999px; letter-spacing:.6px; }
.card h3 { font-size: 19px !important; font-weight: 700 !important; color: var(--text) !important;
           margin: 10px 0 6px !important; padding:0 !important; line-height:1.25 !important; }
.card .why { color: #b9c1d6; font-size: 14px; line-height: 1.45; margin: 0 0 10px; min-height: 40px; }
.card .terms { color: var(--dim); font-size: 12px; margin-bottom: 8px; }
.chart { width:100%; height: 96px; display:block; }
.fc { display:flex; gap: 14px; align-items: stretch; margin-top: 10px; }
.fc .big { background: #0b1120; border:1px solid var(--line); border-radius: 12px; padding: 9px 12px; min-width: 112px; }
.fc .big .k { color: var(--dim); font-size: 10px; letter-spacing: 1.2px; text-transform: uppercase; font-weight:600; }
.fc .big .v { font-size: 22px; font-weight: 700; color: var(--text); }
.fc .big .r { color: var(--muted); font-size: 11px; }
.fc .txt { color: #cbd3e6; font-size: 13.5px; line-height: 1.45; align-self:center; }
.empty { background: var(--card); border:1px dashed var(--line); border-radius: 16px; padding: 26px; color: var(--muted);
         font-size: 14px; text-align:center; }
.legend { display:flex; gap:16px; color: var(--dim); font-size: 12px; margin: -4px 0 12px; flex-wrap: wrap; }
.legend i { display:inline-block; width:14px; height:3px; border-radius:2px; vertical-align: middle; margin-right:6px; }

.report { background: linear-gradient(135deg, #121a30 0%, #0f1522 60%, #1d1424 100%); border:1px solid #2a3556;
          border-radius: 20px; padding: 22px 24px; }
.report .cols { display:grid; grid-template-columns: 1.6fr 1fr 1fr; gap: 26px; align-items:center; }
.report .label { color: var(--muted); font-size: 11px; letter-spacing: 1.3px; text-transform: uppercase; font-weight:600; }
.cmp { margin-top: 10px; }
.cmp .row { display:grid; grid-template-columns: 120px 1fr 70px; align-items:center; gap: 10px; margin: 8px 0; color: var(--text); font-size: 14px; }
.cmp .track { height: 12px; background: #1b2338; border-radius: 8px; overflow:hidden; }
.cmp .fill { height:100%; border-radius: 8px; }
.cmp .val { text-align:right; font-weight:700; }
.bigstat .v { font-size: 38px; font-weight: 800; color: var(--text); line-height:1.1; }
.bigstat .s { color: var(--muted); font-size: 12px; margin-top: 4px; }
.verdict { margin-top: 14px; font-size: 14px; padding: 10px 14px; border-radius: 12px; }

.rising { display:grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 12px; }
.rise { background: var(--card); border:1px solid var(--line); border-radius: 14px; padding: 12px 14px;
        display:grid; grid-template-columns: 1fr 90px; gap: 8px; align-items:center; }
.rise .t { color: var(--text); font-weight: 600; font-size: 15px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.rise .n { color: var(--muted); font-size: 12px; margin-top: 2px; }
.rise .x { color: var(--orange); font-weight: 700; }
.foot { color: var(--dim); font-size: 12px; margin-top: 26px; text-align:center; }
</style>
"""


@st.cache_resource
def db():
    return get_db()


def utc(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def hm(dt):
    return utc(dt).astimezone(LONDON).strftime("%H:%M")


def short(n):
    n = float(n)
    return f"{n / 1000:.1f}k" if n >= 1000 else f"{n:.0f}"


def ago(dt, now):
    s = max(int((now - utc(dt)).total_seconds()), 0)
    return f"{s // 3600}h {s % 3600 // 60}m" if s >= 3600 else f"{s // 60}m"


def history(terms, now, minutes):
    """Per-minute total for these terms over the `minutes` up to `now` (missing minutes = 0)."""
    since = now - timedelta(minutes=minutes - 1)
    x = np.zeros(minutes)
    for d in db().term_counts.find({"term": {"$in": terms}, "minute": {"$gte": since, "$lte": now}},
                                   {"minute": 1, "count": 1}):
        i = int((utc(d["minute"]) - since).total_seconds() // 60)
        if 0 <= i < minutes:
            x[i] += d["count"]
    return since, x


def svg_img(svg, css_class="", style=""):
    """Streamlit strips raw <svg>, so embed it as an image instead."""
    if 'xmlns=' not in svg:
        svg = svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1)
    b64 = base64.b64encode(svg.encode()).decode()
    return f'<img class="{css_class}" style="{style}" src="data:image/svg+xml;base64,{b64}"/>'


def _path(xs, ys):
    return "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))


def trend_svg(trend, now, uid):
    """Posts per minute (orange), fitted curve (dashed), predicted peak + 90% range (blue), now (grey)."""
    W, H, pad = 400, 96, 4
    since, x = history(trend["terms"], now, CHART_MIN)
    fit = trend.get("fit") if trend.get("status") != "resolved" else None
    show_fit = bool(fit and fit.get("confident"))
    end = now
    if show_fit:
        end = max(now, utc(fit["t0_hi_at"]) + timedelta(minutes=12))
        end = min(end, now + timedelta(minutes=60))
    span = (end - since).total_seconds() / 60 or 1
    X = lambda m: pad + (W - 2 * pad) * m / span           # minutes since `since` -> pixels
    curve_t, curve_y = None, None
    if show_fit:
        start = utc(trend["fit_start"])
        off = (since - start).total_seconds() / 60
        curve_t = np.arange(0, span + 1)
        curve_y = trend.get("baseline_per_min", 0) + rate(curve_t + off, fit["K"], fit["r"], fit.get("t0_curve", fit["t0"]))
    ymax = max(x.max(), curve_y.max() if curve_y is not None else 0, 5) * 1.12
    Y = lambda v: H - pad - (H - 2 * pad) * v / ymax
    xs = [X(i) for i in range(len(x))]
    ys = [Y(v) for v in x]
    parts = [f'<defs><linearGradient id="g{uid}" x1="0" y1="0" x2="0" y2="1">'
             f'<stop offset="0%" stop-color="#ff8a5c" stop-opacity=".45"/>'
             f'<stop offset="100%" stop-color="#ff8a5c" stop-opacity="0"/></linearGradient></defs>']
    if show_fit:
        lo = X((utc(fit["t0_lo_at"]) - since).total_seconds() / 60)
        hi = X((utc(fit["t0_hi_at"]) - since).total_seconds() / 60)
        pk = X((utc(fit["t0_at"]) - since).total_seconds() / 60)
        lo, hi = max(lo, pad), min(hi, W - pad)
        if hi > lo:
            parts.append(f'<rect x="{lo:.1f}" y="{pad}" width="{hi - lo:.1f}" height="{H - 2 * pad}" fill="#7c9cff" opacity=".13" rx="3"/>')
        if pad <= pk <= W - pad:
            parts.append(f'<line x1="{pk:.1f}" x2="{pk:.1f}" y1="{pad}" y2="{H - pad}" stroke="#7c9cff" stroke-width="2"/>')
    parts.append(f'<path d="{_path(xs, ys)} L{xs[-1]:.1f},{H - pad} L{xs[0]:.1f},{H - pad} Z" fill="url(#g{uid})"/>')
    parts.append(f'<path d="{_path(xs, ys)}" fill="none" stroke="#ff8a5c" stroke-width="2" stroke-linejoin="round"/>')
    if show_fit:
        parts.append(f'<path d="{_path([X(t) for t in curve_t], [Y(v) for v in curve_y])}" fill="none" '
                     f'stroke="#e8ecf5" stroke-opacity=".7" stroke-width="1.4" stroke-dasharray="4 4"/>')
    nx = X((now - since).total_seconds() / 60)
    parts.append(f'<line x1="{nx:.1f}" x2="{nx:.1f}" y1="{pad}" y2="{H - pad}" stroke="#5b6580" stroke-dasharray="2 3"/>')
    return svg_img(f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" preserveAspectRatio="none">{"".join(parts)}</svg>', "chart")


def spark_svg(x, color="#7c9cff"):
    W, H = 90, 30
    m = max(x.max(), 1) * 1.1
    xs = [W * i / max(len(x) - 1, 1) for i in range(len(x))]
    ys = [H - 2 - (H - 4) * v / m for v in x]
    return svg_img(f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" preserveAspectRatio="none">'
                   f'<path d="{_path(xs, ys)}" fill="none" stroke="{color}" stroke-width="1.6"/></svg>',
                   style="width:90px;height:30px")


def trend_card(t, now, uid):
    label = "Resolved" if t.get("status") == "resolved" else t.get("status_label", "Rising")
    c = STATUS_COLOURS[label]
    badge = (f'<span class="badge" style="color:{c};background:{c}1f;border:1px solid {c}55;'
             f'box-shadow:0 0 14px {c}33">{label.upper()}</span>')
    fit = t.get("fit") or {}
    if t.get("status") == "resolved":
        sc = t.get("score", {})
        big = (f'<div class="big"><div class="k">Peaked</div><div class="v mono">{hm(sc["actual_peak"])}</div>'
               f'<div class="r">graded ✓</div></div>')
        if sc.get("median_model_err") is not None:
            txt = (f'Forecasts were off by <b>{sc["median_model_err"]:.0f} min</b> (naive guess: '
                   f'{sc["median_naive_err"]:.0f} min). The 90% range caught the peak {sc["coverage"]:.0%} of the time.')
        else:
            txt = "Peaked before Peak could make a confident forecast."
    elif fit.get("confident"):
        more = max(fit["K"] - fit["so_far"], 0)
        big = (f'<div class="big"><div class="k">Peak ≈</div><div class="v mono">{hm(fit["t0_at"])}</div>'
               f'<div class="r mono">{hm(fit["t0_lo_at"])}–{hm(fit["t0_hi_at"])}</div></div>'
               f'<div class="big"><div class="k">Still to come</div><div class="v mono">~{short(more)}</div>'
               f'<div class="r">posts</div></div>')
        txt = escape(t.get("ai_sentence") or t.get("template_sentence", ""))
    else:
        big = '<div class="big"><div class="k">Peak ≈</div><div class="v mono">…</div><div class="r">fitting</div></div>'
        txt = escape(t.get("template_sentence") or "Gathering a few minutes of data before forecasting.")
    return (f'<div class="card {"resolved" if label == "Resolved" else ""}">'
            f'<div class="top"><span class="chip">{escape(t.get("category", "other"))} · since {hm(t["created_at"])}</span>{badge}</div>'
            f'<h3>{escape(t["title"])}</h3><p class="why">{escape(t.get("one_line") or "")}</p>'
            f'<div class="terms">{" · ".join(escape(x) for x in t["terms"][:5])}</div>'
            f'{trend_svg(t, now, uid)}'
            f'<div class="fc">{big}<div class="txt">{txt}</div></div></div>')


def report_html():
    scored = [t["score"] for t in db().trends.find({"status": "resolved", "score.n_forecasts": {"$gt": 0}}, {"score": 1})]
    if not scored:
        return ('<div class="report"><div class="label">How good are Peak\'s forecasts?</div>'
                '<p style="color:#b9c1d6;font-size:15px;margin:10px 0 0">No trends have finished yet. When one does, '
                'Peak grades every forecast it made against a naive guess that says <i>"the peak is right now"</i>, '
                'and the results appear here automatically.</p></div>')
    model = float(np.median([s["median_model_err"] for s in scored]))
    naive = float(np.median([s["median_naive_err"] for s in scored]))
    covered = [c for s in scored for c in s["covered"]]
    hit = float(np.mean(covered))
    top = max(model, naive, 1)
    better = model < naive
    verdict = (f'<div class="verdict" style="background:#34d39914;border:1px solid #34d39944;color:#a7f3d0">'
               f'Peak\'s forecasts land <b>{naive - model:.1f} min closer</b> to the real peak than the naive guess.</div>'
               if better else
               f'<div class="verdict" style="background:#fbbf2414;border:1px solid #fbbf2444;color:#fde68a">'
               f'Honest result: the naive guess is currently as good or better.</div>')
    return (f'<div class="report"><div class="cols"><div>'
            f'<div class="label">Peak-time error · lower is better</div><div class="cmp">'
            f'<div class="row"><span>Peak model</span><div class="track"><div class="fill" style="width:{100 * model / top:.0f}%;'
            f'background:linear-gradient(90deg,#7c9cff,#a5b4fc)"></div></div><span class="val mono">{model:.1f}m</span></div>'
            f'<div class="row"><span style="color:#8a94ad">Naive guess</span><div class="track"><div class="fill" style="width:{100 * naive / top:.0f}%;'
            f'background:#475069"></div></div><span class="val mono" style="color:#8a94ad">{naive:.1f}m</span></div></div>{verdict}</div>'
            f'<div class="bigstat"><div class="label">90% range hit rate</div><div class="v mono">{hit:.0%}</div>'
            f'<div class="s">aim: about 90%</div></div>'
            f'<div class="bigstat"><div class="label">Graded</div><div class="v mono">{len(scored)}</div>'
            f'<div class="s">trends · {len(covered)} forecasts</div></div></div></div>')


@st.fragment(run_every=15)
def live():
    status = db().status.find_one({"_id": "worker"})
    if not status:
        st.html('<div class="hero"><div><div class="brand">Peak</div></div></div>'
                '<div class="empty">Waiting for the worker to start…</div>')
        return

    # "now" is the latest minute the worker finished, so replays look exactly like live
    now = utc(status["minute"])
    stale = (datetime.now(timezone.utc) - utc(status["updated_at"])).total_seconds() > 150
    if stale:
        pill = ("OFFLINE", "#f87171")
    elif status["warming_up"]:
        pill = ("WARMING UP", "#fbbf24")
    else:
        pill = ("REPLAY" if status.get("replay") else "LIVE", "#a78bfa" if status.get("replay") else "#34d399")

    recent = list(db().trends.find({"$or": [{"status": {"$nin": ["resolved", "expired"]}},
                                             {"status": "resolved", "resolved_at": {"$gte": now - timedelta(hours=2)}}]})
                  .sort("last_flag", -1).limit(30))
    shown = [t for t in recent if not t.get("hidden") and t.get("title")]
    shown.sort(key=lambda t: t.get("status") == "resolved")  # live trends first
    n_live = sum(t.get("status") != "resolved" for t in shown)
    n_pending = sum("explained_at" not in t for t in recent)
    n_hidden = sum(1 for t in recent if t.get("hidden"))
    n_resolved = db().trends.count_documents({"status": "resolved"})

    html = [CSS]
    html.append(f'<div class="hero"><div><div class="brand">Peak</div>'
                f'<div class="tagline">Spots what Bluesky is suddenly talking about, forecasts when it will peak, '
                f'then grades itself.</div></div>'
                f'<span class="pill" style="color:{pill[1]};border-color:{pill[1]}55;background:{pill[1]}12">'
                f'<span class="dot"></span>{pill[0]}</span></div>')
    html.append('<div class="stats">'
                f'<div class="stat"><div class="k">Posts / second</div><div class="v mono">{status["posts_per_sec"]}</div>'
                f'<div class="s">English posts, whole firehose</div></div>'
                f'<div class="stat"><div class="k">Live trends</div><div class="v mono">{n_live}</div>'
                f'<div class="s">{n_resolved} resolved so far</div></div>'
                f'<div class="stat"><div class="k">Words tracked</div><div class="v mono">{short(status.get("baselines", 0)) if status.get("baselines") else "—"}</div>'
                f'<div class="s">each with its own normal level</div></div>'
                f'<div class="stat"><div class="k">Uptime</div><div class="v mono">{ago(status["started_at"], datetime.now(timezone.utc))}</div>'
                f'<div class="s">running on its own</div></div></div>')
    if stale:
        html.append('<div class="warm" style="border-color:#f8717155;color:#fca5a5">The worker hasn\'t reported for over '
                    '2 minutes. Is it running?</div>')
    elif status["warming_up"]:
        done = (config.WARMUP_MINUTES - status["warmup_left_min"]) / config.WARMUP_MINUTES
        html.append(f'<div class="warm"><div class="row"><span>Warming up: learning what normal looks like for every word</span>'
                    f'<span class="mono">{status["warmup_left_min"]} min left</span></div>'
                    f'<div class="bar"><div style="width:{100 * done:.0f}%"></div></div></div>')

    note = f' · explaining {n_pending} new…' if n_pending else ""
    note += f' · {n_hidden} hidden as unsuitable' if n_hidden else ""
    html.append(f'<div class="section"><h2>Trends</h2><span class="hint">words far above their normal level, '
                f'two minutes in a row{note}</span></div>')
    if shown:
        html.append('<div class="legend"><span><i style="background:#ff8a5c"></i>posts per minute</span>'
                    '<span><i style="background:#e8ecf5;opacity:.7"></i>fitted curve</span>'
                    '<span><i style="background:#7c9cff"></i>predicted peak &amp; 90% range</span>'
                    '<span><i style="background:#5b6580"></i>now</span></div>')
        html.append('<div class="grid">' + "".join(trend_card(t, now, i) for i, t in enumerate(shown)) + '</div>')
    else:
        html.append('<div class="empty">No trends right now. Peak is watching every word; the moment one takes off, '
                    'it appears here with an explanation and a forecast.</div>')

    html.append('<div class="section"><h2>Report card</h2><span class="hint">Peak checks its own forecasts</span></div>')
    html.append(report_html())

    html.append('<div class="section"><h2>Rising right now</h2><span class="hint">not trends yet, just ones to watch</span></div>')
    rising = status.get("rising", [])
    if status["warmup_left_min"] > config.WARMUP_MINUTES - 3 or not rising:
        html.append('<div class="empty">Collecting a few minutes of data first…</div>')
    else:
        cards = []
        for r in rising:
            _, x = history([r["term"]], now, 45)
            mult = r["count"] / max(r["baseline"], 1)
            cards.append(f'<div class="rise"><div><div class="t">{escape(r["term"])}</div>'
                         f'<div class="n mono"><span class="x">×{mult:.1f}</span> · {r["count"]}/min, usually {r["baseline"]:.0f}</div></div>'
                         f'{spark_svg(x)}</div>')
        html.append('<div class="rising">' + "".join(cards) + '</div>')
    html.append(f'<div class="foot">Data up to {hm(now)} London time · refreshes every 15 s · '
                f'Bluesky Jetstream → MongoDB Atlas (time series + vector search) → Voyage AI → Groq</div>')
    st.html("".join(html))


live()
