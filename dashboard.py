"""Peak dashboard: reads from MongoDB only. Run with: streamlit run dashboard.py
Drawn as hand-made HTML and SVG inside Streamlit. Style rules: flat surfaces, neutral borders,
high contrast, one spacing scale, IBM Plex Sans + Plex Mono, colour only where it carries data."""
import base64
import os
from datetime import datetime, timedelta, timezone
from html import escape
from zoneinfo import ZoneInfo
import numpy as np
import streamlit as st
import config
from db import get_db
from forecast import rate

LONDON = ZoneInfo("Europe/London")
# colour carries meaning only: orange = real posts, blue = forecast, status colours below
ORANGE, BLUE, GREY = "#ff9466", "#4fb3ff", "#9aa1ad"
STATUS_COLOURS = {"Rising": "#4ade80", "Peaking": "#fbbf24", "Fading": BLUE, "Resolved": GREY}
CHART_MIN = 90  # minutes of history on trend charts

st.set_page_config(page_title="Peak: live trend radar", layout="wide", initial_sidebar_state="collapsed")

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;600&display=swap');
:root {
  --bg:#0d0f13; --surface:#161a20; --raised:#1d222a; --line:#2c323c;
  --text:#f3f5f8; --muted:#c3c9d3; --dim:#9aa1ad;
  --s1:4px; --s2:8px; --s3:12px; --s4:16px; --s5:24px; --s6:32px; --s7:48px;
  --r:10px;
}
html, body, .stApp, [data-testid="stAppViewContainer"] { background: var(--bg) !important; }
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"], footer,
[data-testid="stStatusWidget"] { display: none !important; }
.block-container { padding: var(--s6) var(--s6) var(--s7) !important; max-width: 1280px !important; }
.pk, .pk * { font-family: 'IBM Plex Sans', -apple-system, 'Segoe UI', sans-serif; color: var(--text); }
.pk .mono, .pk .mono * { font-family: 'IBM Plex Mono', ui-monospace, Menlo, monospace; }
.pk p { margin: 0; }

.head { display:flex; justify-content:space-between; align-items:center; padding-bottom: var(--s5);
        margin-bottom: var(--s5); border-bottom: 1px solid var(--line); }
.word { font-size: 32px; font-weight: 700; letter-spacing: -0.5px; line-height: 1; }
.word b { color: var(--orange, #ff9466); }
.lede { color: var(--muted); font-size: 15px; margin-top: var(--s2) !important; }
.state { font-size: 14px; font-weight: 600; display:flex; align-items:center; gap: var(--s2); }
.state .d { width: 10px; height: 10px; border-radius: 50%; }

.strip { display:grid; grid-template-columns: repeat(4, 1fr); background: var(--surface);
         border: 1px solid var(--line); border-radius: var(--r); margin-bottom: var(--s5); }
.strip > div { padding: var(--s4) var(--s5); border-left: 1px solid var(--line); }
.strip > div:first-child { border-left: none; }
.strip .k { color: var(--dim); font-size: 13px; }
.strip .v { font-size: 28px; font-weight: 600; margin-top: var(--s1); }

.note { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r);
        padding: var(--s3) var(--s4); margin-bottom: var(--s5); font-size: 14px; color: var(--muted); }
.note .row { display:flex; justify-content:space-between; margin-bottom: var(--s2); }
.track { height: 6px; background: var(--raised); border-radius: 3px; overflow: hidden; }
.track > div { height: 100%; background: var(--blue, #4fb3ff); }

.sec { display:flex; align-items:baseline; gap: var(--s3); margin: var(--s6) 0 var(--s3); }
.sec h2 { font-size: 20px !important; font-weight: 600 !important; margin: 0 !important; padding: 0 !important; }
.sec span { color: var(--dim); font-size: 14px; }
.key { display:flex; gap: var(--s4); flex-wrap: wrap; color: var(--dim); font-size: 13px; margin-bottom: var(--s3); }
.key i { display:inline-block; width: 16px; height: 3px; vertical-align: middle; margin-right: var(--s2); }

.grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(360px, 1fr)); gap: var(--s4); }
.card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r); padding: var(--s4); }
.card h3 { font-size: 18px !important; font-weight: 600 !important; line-height: 1.3 !important;
           margin: 0 !important; padding: 0 !important; }
.meta { color: var(--dim); font-size: 13px; margin-top: var(--s1) !important; }
.meta .st { font-weight: 600; }
.why { color: var(--muted); font-size: 14px; line-height: 1.5; margin: var(--s3) 0 !important; }
.chart { width: 100%; height: 96px; display: block; margin-bottom: var(--s3); }
.fc { display:grid; grid-template-columns: auto auto 1fr; gap: var(--s4); align-items: start;
      border-top: 1px solid var(--line); padding-top: var(--s3); }
.fc .k { color: var(--dim); font-size: 12px; }
.fc .v { font-size: 22px; font-weight: 600; margin-top: var(--s1); }
.fc .r { color: var(--dim); font-size: 12px; margin-top: var(--s1); }
.fc .t { color: var(--muted); font-size: 14px; line-height: 1.5; }
.card.done { background: var(--bg); }
.empty { border: 1px dashed var(--line); border-radius: var(--r); padding: var(--s5); color: var(--muted);
         font-size: 15px; text-align: center; }

.report { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r); padding: var(--s5);
          display:grid; grid-template-columns: 2fr 1fr 1fr; gap: var(--s6); }
.report .k { color: var(--dim); font-size: 13px; margin-bottom: var(--s3) !important; }
.cmp { display:grid; grid-template-columns: 110px 1fr 64px; gap: var(--s3); align-items: center; margin-bottom: var(--s2); font-size: 15px; }
.cmp .bar { height: 14px; background: var(--raised); border-radius: 3px; overflow: hidden; }
.cmp .bar > div { height: 100%; }
.cmp .n { text-align: right; font-weight: 600; }
.verdict { font-size: 15px; color: var(--muted); margin-top: var(--s3) !important; }
.verdict b { color: var(--text); }
.big { font-size: 40px; font-weight: 600; line-height: 1; }
.small { color: var(--dim); font-size: 13px; margin-top: var(--s2) !important; }

.board { grid-template-columns: 2fr 1fr 1fr 1fr; }
.wlt { font-size: 15px; color: var(--muted); margin-top: var(--s3) !important; }
.wlt b { color: var(--text); }
.called { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r); padding: var(--s5); }
.called .claim { font-size: 22px; font-weight: 600; line-height: 1.35; }
.called .claim b { color: var(--blue, #4fb3ff); }
.called .claim em { font-style: normal; color: var(--orange, #ff9466); }
.called .chart2 { width: 100%; height: 150px; display: block; margin: var(--s4) 0 var(--s3); }
.rows { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r); }
.rrow { display:grid; grid-template-columns: 1fr 120px 200px; gap: var(--s4); align-items: center;
        padding: var(--s2) var(--s4); border-top: 1px solid var(--line); font-size: 15px; }
.rrow:first-child { border-top: none; }
.rrow .x { color: var(--orange, #ff9466); font-weight: 600; }
.rrow .c { color: var(--dim); font-size: 13px; }
.foot { color: var(--dim); font-size: 13px; margin-top: var(--s6) !important; text-align: center; }
</style>
"""


@st.cache_resource
def db():
    # run.sh points the dashboard at the replay database during a replay
    return get_db(os.getenv("PEAK_DASH_DB") or None)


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


def clean(text):
    """LLM text: no em dashes on screen, and safe to put in HTML."""
    text = (text or "").replace(" — ", ", ").replace("—", ", ").replace("‑", "-")
    return escape(text)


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
    svg = svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1)
    b64 = base64.b64encode(svg.encode()).decode()
    return f'<img class="{css_class}" style="{style}" alt="" src="data:image/svg+xml;base64,{b64}"/>'


def _path(xs, ys):
    return "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))


def trend_svg(trend, now):
    """Posts per minute (orange), fitted curve (dashed), predicted peak and 90% range (blue), now (grey)."""
    W, H, pad = 400, 96, 3
    since, x = history(trend["terms"], now, CHART_MIN)
    fit = trend.get("fit") if trend.get("status") != "resolved" else None
    show_fit = bool(fit and fit.get("confident"))
    end = now
    if show_fit:
        end = min(max(now, utc(fit["t0_hi_at"]) + timedelta(minutes=10)), now + timedelta(minutes=60))
    span = (end - since).total_seconds() / 60 or 1
    X = lambda m: pad + (W - 2 * pad) * m / span           # minutes since `since` -> pixels
    curve_t = curve_y = None
    if show_fit:
        off = (since - utc(trend["fit_start"])).total_seconds() / 60
        curve_t = np.arange(0, span + 1)
        curve_y = trend.get("baseline_per_min", 0) + rate(curve_t + off, fit["K"], fit["r"], fit.get("t0_curve", fit["t0"]))
    ymax = max(x.max(), curve_y.max() if curve_y is not None else 0, 5) * 1.12
    Y = lambda v: H - pad - (H - 2 * pad) * v / ymax
    xs, ys = [X(i) for i in range(len(x))], [Y(v) for v in x]
    parts = []
    if show_fit:
        lo = max(X((utc(fit["t0_lo_at"]) - since).total_seconds() / 60), pad)
        hi = min(X((utc(fit["t0_hi_at"]) - since).total_seconds() / 60), W - pad)
        pk = X((utc(fit["t0_at"]) - since).total_seconds() / 60)
        if hi > lo:
            parts.append(f'<rect x="{lo:.1f}" y="{pad}" width="{hi - lo:.1f}" height="{H - 2 * pad}" fill="{BLUE}" opacity=".14"/>')
        if pad <= pk <= W - pad:
            parts.append(f'<line x1="{pk:.1f}" x2="{pk:.1f}" y1="{pad}" y2="{H - pad}" stroke="{BLUE}" stroke-width="2"/>')
    parts.append(f'<path d="{_path(xs, ys)} L{xs[-1]:.1f},{H - pad} L{xs[0]:.1f},{H - pad} Z" fill="{ORANGE}" opacity=".18"/>')
    parts.append(f'<path d="{_path(xs, ys)}" fill="none" stroke="{ORANGE}" stroke-width="2" stroke-linejoin="round"/>')
    if show_fit:
        parts.append(f'<path d="{_path([X(t) for t in curve_t], [Y(v) for v in curve_y])}" fill="none" '
                     f'stroke="#f3f5f8" stroke-opacity=".8" stroke-width="1.4" stroke-dasharray="4 4"/>')
    nx = X((now - since).total_seconds() / 60)
    parts.append(f'<line x1="{nx:.1f}" x2="{nx:.1f}" y1="{pad}" y2="{H - pad}" stroke="{GREY}" stroke-dasharray="2 3"/>')
    return svg_img(f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" preserveAspectRatio="none">{"".join(parts)}</svg>', "chart")


def spark_svg(x):
    W, H = 200, 28
    m = max(x.max(), 1) * 1.1
    xs = [W * i / max(len(x) - 1, 1) for i in range(len(x))]
    ys = [H - 2 - (H - 4) * v / m for v in x]
    return svg_img(f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" preserveAspectRatio="none">'
                   f'<path d="{_path(xs, ys)}" fill="none" stroke="{ORANGE}" stroke-width="1.6"/></svg>',
                   style="width:200px;height:28px;display:block")


def trend_card(t, now):
    label = "Resolved" if t.get("status") == "resolved" else t.get("status_label", "Rising")
    fit = t.get("fit") or {}
    if t.get("status") == "resolved":
        sc = t.get("score", {})
        boxes = (f'<div><p class="k">Peaked at</p><p class="v mono">{hm(sc["actual_peak"])}</p></div><div></div>')
        if sc.get("median_model_err") is not None:
            txt = (f'Forecasts were off by {sc["median_model_err"]:.1f} min; the naive guess by '
                   f'{sc["median_naive_err"]:.1f} min. The range caught the peak {sc["coverage"]:.0%} of the time.')
        else:
            txt = "Peaked before Peak could make a confident forecast."
    elif fit.get("confident"):
        more = max(fit["K"] - fit["so_far"], 0)
        boxes = (f'<div><p class="k">Peak around</p><p class="v mono">{hm(fit["t0_at"])}</p>'
                 f'<p class="r mono">{hm(fit["t0_lo_at"])} to {hm(fit["t0_hi_at"])}</p></div>'
                 f'<div><p class="k">Still to come</p><p class="v mono">{short(more)}</p><p class="r">posts</p></div>')
        # use the AI's wording only while it still matches the numbers shown (peak within 2 min, posts within 30%)
        ai_ok = (t.get("ai_sentence") and t.get("ai_t0") is not None
                 and t.get("status_label") in ("Rising", "Peaking") and abs(fit["t0"] - t["ai_t0"]) <= 2
                 and abs(more - t.get("ai_more", -1e9)) <= max(0.3 * more, 50))
        txt = clean(t["ai_sentence"] if ai_ok else t.get("template_sentence", ""))
    else:
        boxes = '<div><p class="k">Peak around</p><p class="v mono">...</p></div><div></div>'
        txt = clean(t.get("template_sentence") or "Gathering a few minutes of data before forecasting.")
    colour = STATUS_COLOURS[label]
    return (f'<div class="card{" done" if label == "Resolved" else ""}">'
            f'<h3>{clean(t["title"])}</h3>'
            f'<p class="meta"><span class="st" style="color:{colour}">{label}</span> · {clean(t.get("category", "other"))}'
            f' · since {hm(t["created_at"])} · {", ".join(clean(x) for x in t["terms"][:4])}</p>'
            f'<p class="why">{clean(t.get("one_line"))}</p>'
            f'{trend_svg(t, now)}'
            f'<div class="fc">{boxes}<p class="t">{txt}</p></div></div>')


def report_html():
    scored = [t["score"] for t in db().trends.find({"status": "resolved", "score.n_forecasts": {"$gt": 0}}, {"score": 1})]
    if not scored:
        return ('<div class="empty">No trend has finished yet. When one does, Peak grades every forecast it made '
                'against a naive guess that the peak is happening right now, and the result shows up here.</div>')
    model = float(np.median([s["median_model_err"] for s in scored]))
    naive = float(np.median([s["median_naive_err"] for s in scored]))
    covered = [c for s in scored for c in s["covered"]]
    top = max(model, naive, 1)
    if model < naive:
        verdict = f'Peak lands <b>{naive - model:.1f} min closer</b> to the real peak than the naive guess.'
    else:
        verdict = f'The naive guess is currently <b>as good or better</b> than Peak ({naive:.1f} vs {model:.1f} min).'
    return (f'<div class="report"><div><p class="k">Median error in peak time (lower is better)</p>'
            f'<div class="cmp"><span>Peak</span><div class="bar"><div style="width:{100 * model / top:.0f}%;background:{BLUE}"></div></div>'
            f'<span class="n mono">{model:.1f} min</span></div>'
            f'<div class="cmp"><span style="color:var(--dim)">Naive guess</span><div class="bar"><div style="width:{100 * naive / top:.0f}%;background:#5c6370"></div></div>'
            f'<span class="n mono" style="color:var(--dim)">{naive:.1f} min</span></div>'
            f'<p class="verdict">{verdict}</p></div>'
            f'<div><p class="k">90% range hit rate</p><p class="big mono">{np.mean(covered):.0%}</p>'
            f'<p class="small">should be close to 90%</p></div>'
            f'<div><p class="k">Graded so far</p><p class="big mono">{len(scored)}</p>'
            f'<p class="small">trends, {len(covered)} forecasts</p></div></div>')


def called_svg(c):
    """The trend's posts per minute (orange), when Peak made the call (grey), what it said
    (blue line and 90% range) and the real peak (white dot)."""
    W, H, pad = 800, 150, 4
    x = np.asarray(c["series"], dtype=float)
    x = np.convolve(x, np.ones(3) / 3, mode="same")   # the 3-minute average Peak is graded on
    start = utc(c["start"])
    span = max(len(x) - 1, 1)
    X = lambda dt: pad + (W - 2 * pad) * ((utc(dt) - start).total_seconds() / 60) / span
    ymax = max(x.max(), 5) * 1.12
    Y = lambda v: H - pad - (H - 2 * pad) * v / ymax
    xs, ys = [pad + (W - 2 * pad) * i / span for i in range(len(x))], [Y(v) for v in x]
    lo, hi = max(X(c["t0_lo_at"]), pad), min(X(c["t0_hi_at"]), W - pad)
    made, said, real = X(c["made_at"]), X(c["t0_at"]), X(c["actual"])
    peak_y = Y(x[min(int(round((utc(c["actual"]) - start).total_seconds() / 60)), len(x) - 1)])
    parts = [f'<rect x="{lo:.1f}" y="{pad}" width="{max(hi - lo, 0):.1f}" height="{H - 2 * pad}" fill="{BLUE}" opacity=".12"/>',
             f'<path d="{_path(xs, ys)} L{xs[-1]:.1f},{H - pad} L{xs[0]:.1f},{H - pad} Z" fill="{ORANGE}" opacity=".18"/>',
             f'<path d="{_path(xs, ys)}" fill="none" stroke="{ORANGE}" stroke-width="2" stroke-linejoin="round"/>',
             f'<line x1="{made:.1f}" x2="{made:.1f}" y1="{pad}" y2="{H - pad}" stroke="{GREY}" stroke-width="2" stroke-dasharray="3 3"/>',
             f'<line x1="{said:.1f}" x2="{said:.1f}" y1="{pad}" y2="{H - pad}" stroke="{BLUE}" stroke-width="2"/>',
             f'<circle cx="{real:.1f}" cy="{peak_y:.1f}" r="5" fill="#f3f5f8"/>']
    return svg_img(f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" preserveAspectRatio="none">{"".join(parts)}</svg>', "chart2")


def called_html(s):
    """Peak's best fair call on saved posts: the right forecast made furthest ahead of the peak."""
    c = (s or {}).get("called_it")
    if not c:
        return ('<div class="empty">No called peak yet. When Peak forecasts a real peak to within 10% of its warning time, '
                'at least 5 minutes before it happens, the best one shows up here with its timestamps.</div>')
    return (f'<div class="called"><p class="claim">At <b>{hm(c["made_at"])}</b>, Peak said '
            f'"{clean(c["title"])}" would peak around <b>{hm(c["t0_at"])}</b>. It peaked at <em>{hm(c["actual"])}</em>. '
            f'The simple guess ("it\'s peaking now") would have been {c["lead"]:.0f} min off.</p>'
            f'<p class="why">{clean(c.get("one_line") or "")}</p>'
            f'<div class="key"><span><i style="background:{ORANGE}"></i>posts per minute (3-minute average)</span>'
            f'<span><i style="background:{GREY}"></i>when Peak made the call</span>'
            f'<span><i style="background:{BLUE}"></i>what it predicted, with 90% range</span>'
            f'<span><i style="background:#f3f5f8;height:8px;width:8px;border-radius:50%"></i>real peak</span></div>'
            f'{called_svg(c)}'
            f'<p class="small">Called {c["lead"]:.0f} min ahead, {c["err"]:.1f} min off, using only posts up to {hm(c["made_at"])}. '
            f'{s["good_calls"]} of {s["graded"]} graded trends had a call this good (at least 5 min ahead, off by at most 10% of the warning time). '
            f'Times are London time.</p></div>')


def scoreboard_html(s):
    """The backtest's results: saved posts replayed through the same detector and forecaster.
    Live: every saved hour of real posts. Replay: just the replayed file."""
    if not s:
        return '<div class="empty">No backtest yet. Run <span class="mono">python backtest.py</span> to grade Peak on every saved hour of real posts.</div>'
    hours = f'{s["hours"]:.1f} hours of saved Bluesky posts'
    fa = (f'{s["false_alarm_rate"]:.0%}' if s["false_alarm_rate"] is not None else "n/a")
    fa_small = f'{s["fizzled"]} of {s["flagged"]} flagged spikes fizzled'
    if not s["graded"]:
        return (f'<div class="empty">Checked {hours}: {s["flagged"]} spikes flagged, none has finished with a forecast to grade yet. '
                f'Leave Peak running live to collect more.</div>')
    model, naive = s["median_model_err"], s["median_naive_err"]
    top = max(model, naive, 1)
    p = s.get("p_value")
    if p is None:
        sig = "too few trends for a significance test yet (needs 6)"
    elif p < 0.05:
        sig = f"<b>statistically significant</b> (p = {p:.3f})"
    else:
        sig = f"not statistically significant yet (p = {p:.2f})"
    return (f'<div class="report board"><div><p class="k">Median error in peak time, all forecasts (lower is better)</p>'
            f'<div class="cmp"><span>Peak</span><div class="bar"><div style="width:{100 * model / top:.0f}%;background:{BLUE}"></div></div>'
            f'<span class="n mono">{model:.1f} min</span></div>'
            f'<div class="cmp"><span style="color:var(--dim)">Naive guess</span><div class="bar"><div style="width:{100 * naive / top:.0f}%;background:#5c6370"></div></div>'
            f'<span class="n mono" style="color:var(--dim)">{naive:.1f} min</span></div>'
            f'<p class="wlt">Peak beat the naive guess on <b>{s["wins"]}</b> trends, tied <b>{s["ties"]}</b>, lost <b>{s["losses"]}</b>; {sig}.</p></div>'
            f'<div><p class="k">90% range hit rate</p><p class="big mono">{s["coverage"]:.0%}</p>'
            f'<p class="small">should be close to 90%</p></div>'
            f'<div><p class="k">False alarms</p><p class="big mono">{fa}</p>'
            f'<p class="small">{fa_small}</p></div>'
            f'<div><p class="k">Graded</p><p class="big mono">{s["graded"]}</p>'
            f'<p class="small">trends, {s["n_forecasts"]} forecasts, from {hours}</p></div></div>')


@st.fragment(run_every=int(os.getenv("PEAK_REFRESH_S", "15")))
def live():
    try:
        render()
    except Exception as e:  # e.g. Atlas briefly switching servers: keep the page up and try again next refresh
        from pymongo.errors import PyMongoError
        if not isinstance(e, PyMongoError):
            raise
        st.html(CSS + '<div class="pk"><div class="head"><p class="word">Peak<b>.</b></p></div>'
                '<div class="note">Reconnecting to the database. The page refreshes on its own.</div></div>')


def render():
    status = db().status.find_one({"_id": "worker"})
    if not status:
        st.html(CSS + '<div class="pk"><div class="head"><p class="word">Peak</p></div>'
                '<div class="empty">Waiting for the worker to start.</div></div>')
        return

    # "now" is the latest minute the worker finished, so replays look exactly like live
    now = utc(status["minute"])
    stale = (datetime.now(timezone.utc) - utc(status["updated_at"])).total_seconds() > 150
    if stale:
        state = ("Offline", "#f87171")
    elif status["warming_up"]:
        state = ("Warming up", "#fbbf24")
    else:
        state = ("Replay", BLUE) if status.get("replay") else ("Live", "#4ade80")

    recent = list(db().trends.find({"$or": [{"status": {"$nin": ["resolved", "expired"]}},
                                             {"status": "resolved", "resolved_at": {"$gte": now - timedelta(hours=2)}}]})
                  .sort("last_flag", -1).limit(30))
    shown = [t for t in recent if not t.get("hidden") and t.get("title")]
    shown.sort(key=lambda t: t.get("status") == "resolved")  # live trends first
    n_live = sum(t.get("status") != "resolved" for t in shown)
    n_pending = sum("explained_at" not in t for t in recent)
    n_wait = sum(1 for t in recent if t.get("hidden_reason") == "AI unavailable")
    n_hidden = sum(1 for t in recent if t.get("hidden")) - n_wait
    words = short(status["baselines"]) if status.get("baselines") else "0"

    h = [CSS, '<div class="pk">']
    h.append(f'<div class="head"><div><p class="word">Peak<b>.</b></p>'
             f'<p class="lede">Finds what Bluesky is suddenly talking about, predicts when each topic will peak, '
             f'and checks how right it was.</p></div>'
             f'<p class="state" style="color:{state[1]}"><span class="d" style="background:{state[1]}"></span>{state[0]}</p></div>')
    h.append('<div class="strip">'
             f'<div><p class="k">Posts per second</p><p class="v mono">{status["posts_per_sec"]}</p></div>'
             f'<div><p class="k">Live trends</p><p class="v mono">{n_live}</p></div>'
             f'<div><p class="k">Uptime</p><p class="v mono">{ago(status["started_at"], datetime.now(timezone.utc))}</p></div>'
             f'<div><p class="k">Words watched</p><p class="v mono">{words}</p></div></div>')
    if stale:
        h.append('<div class="note" style="color:#fca5a5">The worker has not reported for over 2 minutes. Is it running?</div>')
    elif status["warming_up"]:
        done = (config.WARMUP_MINUTES - status["warmup_left_min"]) / config.WARMUP_MINUTES
        h.append(f'<div class="note"><div class="row"><span>Learning what normal looks like for every word</span>'
                 f'<span class="mono">{status["warmup_left_min"]} min left</span></div>'
                 f'<div class="track"><div style="width:{100 * done:.0f}%"></div></div></div>')

    if any(w in (status.get("replay_file") or "") for w in ("SIMULATED", "TEST")):
        h.append('<div class="note" style="border:1px solid #e5a50a;color:#e5a50a">SIMULATED: a made-up trend added to '
                 'real Bluesky posts, to show forecasting. Not a real event.</div>')
    if status.get("record_only"):
        h.append('<div class="note">Record-only mode: saving posts and spotting spikes, with AI explanations '
                 'switched off to save the free AI allowance. Spikes are graded on the Scoreboard.</div>')
    extra = f", explaining {n_pending} new" if n_pending else ""
    extra += f", {n_hidden} hidden as unsuitable" if n_hidden else ""
    extra += f", {n_wait} waiting for the AI (free allowance used up)" if n_wait else ""
    h.append(f'<div class="sec"><h2>Trends</h2><span>words used far more than usual, two minutes in a row{extra}</span></div>')
    if shown:
        h.append(f'<div class="key"><span><i style="background:{ORANGE}"></i>posts per minute</span>'
                 f'<span><i style="background:#f3f5f8"></i>fitted curve</span>'
                 f'<span><i style="background:{BLUE}"></i>predicted peak and 90% range</span>'
                 f'<span><i style="background:{GREY}"></i>now</span></div>')
        h.append('<div class="grid">' + "".join(trend_card(t, now) for t in shown) + '</div>')
    else:
        h.append('<div class="empty">No trends right now. When a word takes off, it appears here with an '
                 'explanation and a forecast.</div>')

    h.append('<div class="sec"><h2>Report card</h2><span>Peak grades its own forecasts</span></div>')
    h.append(report_html())

    board = db().scoreboard.find_one({"_id": "backtest"})
    if status.get("replay"):
        what = "this replay's file, graded the same way"
        until = board and board.get("graded_until")
        if not until or now < utc(until):
            # the file is graded in the background in seconds; don't show the answer before the replay gets there
            board = "wait"
    else:
        what = "every saved hour of real posts, replayed and graded the same way"
    wait = ('<div class="empty">Appears once this replay\'s trends have finished, so it never gives away '
            'a peak before the replay reaches it.</div>')
    h.append('<div class="sec"><h2>Called it</h2><span>Peak\'s best forecast, made before the peak</span></div>')
    h.append(wait if board == "wait" else called_html(board))

    h.append(f'<div class="sec"><h2>Scoreboard</h2><span>{what}</span></div>')
    h.append(wait if board == "wait" else scoreboard_html(board))

    h.append('<div class="sec"><h2>Rising right now</h2><span>above their usual level, not trends yet</span></div>')
    rising = status.get("rising", [])
    if status["warmup_left_min"] > config.WARMUP_MINUTES - 3 or not rising:
        h.append('<div class="empty">Collecting a few minutes of data first.</div>')
    else:
        rows = []
        for r in rising:
            _, x = history([r["term"]], now, 45)
            rows.append(f'<div class="rrow"><span>{clean(r["term"])}</span>'
                        f'<span class="mono"><span class="x">{r["count"] / max(r["baseline"], 1):.1f}x</span> '
                        f'<span class="c">{r["count"]}/min</span></span>{spark_svg(x)}</div>')
        h.append('<div class="rows">' + "".join(rows) + '</div>')
    h.append(f'<p class="foot">Data up to {hm(now)} London time. Updates every {os.getenv("PEAK_REFRESH_S", "15")} seconds. '
             f'Bluesky Jetstream, MongoDB Atlas time series and vector search, Voyage AI, Groq.</p></div>')
    st.html("".join(h))


live()
