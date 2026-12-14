"""Peak dashboard: reads from MongoDB only. Run with: streamlit run dashboard.py"""
from datetime import datetime, timedelta, timezone
import altair as alt
import pandas as pd
import streamlit as st
import config
from db import get_db

st.set_page_config(page_title="Peak", page_icon="📈", layout="wide")
st.markdown("""
<style>
  .block-container {padding-top: 2rem; max-width: 1200px;}
  [data-testid="stMetricValue"] {font-size: 1.8rem;}
  .term {font-size: 1.25rem; font-weight: 600; margin: 0;}
  .sub {color: #8b93a7; font-size: 0.85rem; margin: 0;}
</style>""", unsafe_allow_html=True)


@st.cache_resource
def db():
    return get_db()


def ago(dt):
    s = int((datetime.now(timezone.utc) - dt.replace(tzinfo=timezone.utc)).total_seconds())
    return f"{s // 3600}h {s % 3600 // 60}m" if s >= 3600 else f"{s // 60}m"


def history(terms, minutes):
    """Per-minute counts for each term over the last `minutes`, with gaps filled as 0."""
    if not terms:
        return {}
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    rows = list(db().term_counts.find({"term": {"$in": terms}, "minute": {"$gte": since}},
                                      {"_id": 0, "term": 1, "minute": 1, "count": 1}))
    df = pd.DataFrame(rows, columns=["term", "minute", "count"])
    idx = pd.date_range(since.replace(second=0, microsecond=0, tzinfo=None), periods=minutes, freq="min")
    out = {}
    for t in terms:
        s = df[df.term == t].set_index("minute")["count"]
        s.index = pd.to_datetime(s.index).tz_localize(None)
        out[t] = s.reindex(idx, fill_value=0).rename_axis("minute").reset_index()
    return out


def sparkline(df, color="#7c9cff", height=70):
    base = alt.Chart(df).encode(
        x=alt.X("minute:T", axis=None),
        y=alt.Y("count:Q", axis=None, scale=alt.Scale(zero=True)),
        tooltip=[alt.Tooltip("minute:T", format="%H:%M"), "count:Q"])
    chart = base.mark_area(opacity=0.25, color=color) + base.mark_line(color=color, strokeWidth=2)
    return chart.properties(height=height).configure_view(strokeWidth=0)


@st.fragment(run_every=15)
def live():
    status = db().status.find_one({"_id": "worker"})
    st.markdown("## 📈 Peak")
    st.markdown('<p class="sub">Spotting what Bluesky is suddenly talking about, as it happens.</p>',
                unsafe_allow_html=True)
    if not status:
        st.info("Waiting for the worker to start…")
        return

    stale = (datetime.now(timezone.utc) - status["updated_at"].replace(tzinfo=timezone.utc)).total_seconds() > 150
    live_trends = list(db().trends.find({"status": {"$ne": "resolved"}}).sort("last_flag", -1).limit(30))
    shown = [t for t in live_trends if not t.get("hidden") and t.get("title")]
    pending = [t for t in live_trends if "explained_at" not in t]
    n_hidden = sum(1 for t in live_trends if t.get("hidden"))
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Posts per second", status["posts_per_sec"])
    c2.metric("Uptime", ago(status["started_at"]))
    c3.metric("Live trends", len(shown))
    c4.metric("Status", "Offline" if stale else ("Warming up" if status["warming_up"] else "Live"))

    if stale:
        st.error("The worker hasn't reported for over 2 minutes. Is it running?")
    elif status["warming_up"]:
        done = config.WARMUP_MINUTES - status["warmup_left_min"]
        st.progress(done / config.WARMUP_MINUTES,
                    text=f"Warming up: learning what normal looks like ({status['warmup_left_min']} min left)")

    st.markdown("### Trends")
    if pending:
        st.caption(f"Explaining {len(pending)} new trend(s)…")
    if not shown:
        st.caption("No trends yet. A word becomes a trend when far more people use it than usual, "
                   "two minutes in a row.")
    else:
        all_terms = sorted({term for t in shown for term in t["terms"]})
        hist = history(all_terms, 90)
        cols = st.columns(3)
        for i, t in enumerate(shown):
            series = sum(hist[term].set_index("minute")["count"] for term in t["terms"]).reset_index()
            with cols[i % 3].container(border=True):
                st.markdown(f'<p class="term">{t["title"]}</p>'
                            f'<p class="sub">{t["category"]} · since {t["created_at"]:%H:%M} · '
                            f'{", ".join(t["terms"][:4])}</p>', unsafe_allow_html=True)
                st.write(t["one_line"])
                st.altair_chart(sparkline(series, "#ff8a5c"), use_container_width=True)
    if n_hidden:
        st.caption(f"{n_hidden} trend(s) hidden as not suitable for the demo.")

    st.markdown("### Rising right now")
    st.caption("Words furthest above their usual level in the last minute. Not trends yet, just ones to watch.")
    rising = status.get("rising", [])
    if status["warmup_left_min"] > config.WARMUP_MINUTES - 3:
        st.caption("Collecting a few minutes of data first…")
        return
    if not rising:
        st.caption("Nothing yet.")
        return
    hist = history([r["term"] for r in rising], 45)
    cols = st.columns(4)
    for i, r in enumerate(rising):
        with cols[i % 4].container(border=True):
            st.markdown(f'<p class="term">{r["term"]}</p>'
                        f'<p class="sub">{r["count"]}/min · usually {r["baseline"]}</p>', unsafe_allow_html=True)
            st.altair_chart(sparkline(hist[r["term"]], height=50), use_container_width=True)
    st.caption(f"Last update {status['minute']:%H:%M} UTC · refreshes every 15 s")


live()
