"""Peak dashboard: reads from MongoDB only. Run with: streamlit run dashboard.py"""
from datetime import datetime, timedelta, timezone
import altair as alt
import numpy as np
import pandas as pd
import streamlit as st
import config
from db import get_db
from forecast import rate

st.set_page_config(page_title="Peak", page_icon="📈", layout="wide")
st.markdown("""
<style>
  .block-container {padding-top: 2rem; max-width: 1200px;}
  [data-testid="stMetricValue"] {font-size: 1.8rem;}
  .term {font-size: 1.2rem; font-weight: 600; margin: 0;}
  .sub {color: #8b93a7; font-size: 0.85rem; margin: 0;}
  .badge {display: inline-block; padding: 1px 9px; border-radius: 10px; font-size: 0.75rem;
          font-weight: 600; margin-left: 6px; vertical-align: middle;}
  .fc {font-size: 0.9rem; color: #c9d1e3; margin: 4px 0 0 0;}
  .nums {font-size: 0.78rem; color: #8b93a7; margin: 2px 0 0 0;}
</style>""", unsafe_allow_html=True)

BADGE = {"Rising": "#3ddc97", "Peaking": "#ffb547", "Fading": "#7c9cff", "Resolved": "#8b93a7"}
ORANGE, BLUE = "#ff8a5c", "#7c9cff"


@st.cache_resource
def db():
    return get_db()


def utc(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def ago(dt, now):
    s = max(int((now - utc(dt)).total_seconds()), 0)
    return f"{s // 3600}h {s % 3600 // 60}m" if s >= 3600 else f"{s // 60}m"


def history(terms, now, minutes):
    """Per-minute total for these terms over the `minutes` up to `now` (gaps = 0)."""
    since = now - timedelta(minutes=minutes - 1)
    rows = list(db().term_counts.find({"term": {"$in": terms}, "minute": {"$gte": since, "$lte": now}},
                                      {"_id": 0, "minute": 1, "count": 1}))
    idx = pd.date_range(since.replace(tzinfo=None), periods=minutes, freq="min")
    if not rows:
        return pd.DataFrame({"minute": idx, "count": 0})
    df = pd.DataFrame(rows)
    df["minute"] = pd.to_datetime(df["minute"]).dt.tz_localize(None)
    s = df.groupby("minute")["count"].sum().reindex(idx, fill_value=0)
    return s.rename_axis("minute").reset_index()


def trend_chart(df, trend, now, height=90):
    """Actual posts per minute, the fitted curve (dashed into the future) and the predicted peak band."""
    layers = []
    base = alt.Chart(df).encode(x=alt.X("minute:T", axis=None),
                                y=alt.Y("count:Q", axis=None, scale=alt.Scale(zero=True)))
    layers += [base.mark_area(opacity=0.22, color=ORANGE), base.mark_line(color=ORANGE, strokeWidth=2)]
    fit = trend.get("fit")
    if fit and fit.get("confident") and trend.get("status") != "resolved":
        start = utc(trend["fit_start"])
        t_first = (pd.Timestamp(df["minute"].iloc[0]).tz_localize("UTC") - start).total_seconds() / 60
        t_end = max((now - start).total_seconds() / 60, fit["t0_hi"]) + 15
        tt = np.arange(t_first, t_end + 1)
        curve = pd.DataFrame({"minute": [(start + timedelta(minutes=float(t))).replace(tzinfo=None) for t in tt],
                              "count": trend.get("baseline_per_min", 0) + rate(tt, fit["K"], fit["r"], fit["t0"])})
        layers.append(alt.Chart(curve).mark_line(color="#e6e9ef", strokeDash=[4, 3], strokeWidth=1.3)
                      .encode(x="minute:T", y="count:Q"))
        band = pd.DataFrame({"a": [utc(fit["t0_lo_at"]).replace(tzinfo=None)], "b": [utc(fit["t0_hi_at"]).replace(tzinfo=None)]})
        layers.append(alt.Chart(band).mark_rect(opacity=0.15, color=BLUE).encode(x="a:T", x2="b:T"))
        peak = pd.DataFrame({"m": [utc(fit["t0_at"]).replace(tzinfo=None)]})
        layers.append(alt.Chart(peak).mark_rule(color=BLUE, strokeWidth=2).encode(x="m:T"))
    nowdf = pd.DataFrame({"m": [now.replace(tzinfo=None)]})
    layers.append(alt.Chart(nowdf).mark_rule(color="#8b93a7", strokeDash=[2, 2]).encode(x="m:T"))
    return alt.layer(*layers).properties(height=height).configure_view(strokeWidth=0)


def sparkline(df, height=50):
    base = alt.Chart(df).encode(x=alt.X("minute:T", axis=None), y=alt.Y("count:Q", axis=None))
    return (base.mark_area(opacity=0.25, color=BLUE) + base.mark_line(color=BLUE, strokeWidth=2)) \
        .properties(height=height).configure_view(strokeWidth=0)


def trend_card(t, now):
    label = "Resolved" if t.get("status") == "resolved" else t.get("status_label", "Rising")
    st.markdown(f'<p class="term">{t["title"]}<span class="badge" style="background:{BADGE[label]}22;'
                f'color:{BADGE[label]}">{label}</span></p>'
                f'<p class="sub">{t["category"]} · since {utc(t["created_at"]):%H:%M} · {", ".join(t["terms"][:4])}</p>',
                unsafe_allow_html=True)
    st.write(t["one_line"])
    st.altair_chart(trend_chart(history(t["terms"], now, 90), t, now), use_container_width=True)
    if t.get("status") == "resolved":
        sc = t.get("score", {})
        err = sc.get("median_model_err")
        st.markdown(f'<p class="fc">Peaked at {utc(sc["actual_peak"]):%H:%M}.</p>'
                    + (f'<p class="nums">Forecast error {err:.0f} min vs naive {sc["median_naive_err"]:.0f} min '
                       f'· range covered peak {sc["coverage"]:.0%} of the time</p>' if err is not None else ""),
                    unsafe_allow_html=True)
    else:
        st.markdown(f'<p class="fc">{t.get("ai_sentence") or t.get("template_sentence", "Forecast coming…")}</p>'
                    + (f'<p class="nums">Now: {t["template_sentence"]}</p>'
                       if t.get("ai_sentence") and t.get("template_sentence") else ""),
                    unsafe_allow_html=True)


def report_card():
    st.markdown("### Report card")
    st.caption("Peak checks its own forecasts. For every forecast made before a trend's real peak, how far off was "
               "the predicted peak time, compared with a naive guess that says 'the peak is right now'?")
    scored = [t["score"] for t in db().trends.find({"status": "resolved", "score.n_forecasts": {"$gt": 0}},
                                                     {"score": 1})]
    if not scored:
        st.caption("No trends have finished yet. Once one does, its forecasts are graded here automatically.")
        return
    model = float(np.median([s["median_model_err"] for s in scored]))
    naive = float(np.median([s["median_naive_err"] for s in scored]))
    covered = [c for s in scored for c in s["covered"]]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Trends graded", len(scored))
    c2.metric("Peak-time error (model)", f"{model:.1f} min")
    c3.metric("Peak-time error (naive)", f"{naive:.1f} min")
    c4.metric("90% range hit rate", f"{np.mean(covered):.0%}", help="Ideally about 90%")
    if model < naive:
        st.success(f"The model's peak forecasts are {naive - model:.1f} min closer than the naive guess "
                   f"(median over {len(scored)} trend(s), {len(covered)} forecasts).")
    else:
        st.warning(f"Honest result: the naive guess is currently as good or better ({naive:.1f} vs {model:.1f} min).")


@st.fragment(run_every=15)
def live():
    status = db().status.find_one({"_id": "worker"})
    st.markdown("## 📈 Peak")
    st.markdown('<p class="sub">Spotting what Bluesky is suddenly talking about, forecasting its peak, '
                'and grading itself.</p>', unsafe_allow_html=True)
    if not status:
        st.info("Waiting for the worker to start…")
        return

    # "now" is the latest minute the worker finished, so replays look exactly like live
    now = utc(status["minute"])
    stale = (datetime.now(timezone.utc) - utc(status["updated_at"])).total_seconds() > 150
    recent = list(db().trends.find({"$or": [{"status": {"$nin": ["resolved", "expired"]}},
                                             {"status": "resolved", "resolved_at": {"$gte": now - timedelta(hours=2)}}]})
                  .sort("last_flag", -1).limit(30))
    shown = [t for t in recent if not t.get("hidden") and t.get("title")]
    shown.sort(key=lambda t: t.get("status") == "resolved")  # live first
    n_live = sum(t.get("status") != "resolved" for t in shown)
    pending = [t for t in recent if "explained_at" not in t]
    n_hidden = sum(1 for t in recent if t.get("hidden"))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Posts per second", status["posts_per_sec"])
    c2.metric("Uptime", ago(status["started_at"], datetime.now(timezone.utc)))
    c3.metric("Live trends", n_live)
    label = "Offline" if stale else ("Warming up" if status["warming_up"] else "Live")
    c4.metric("Status", f"Replay · {label}" if status.get("replay") and not stale else label)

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
        st.caption("Orange: posts per minute · dashed: fitted curve · blue line and band: predicted peak and 90% range "
                   "· grey dotted: now")
        cols = st.columns(3)
        for i, t in enumerate(shown):
            with cols[i % 3].container(border=True):
                trend_card(t, now)
    if n_hidden:
        st.caption(f"{n_hidden} trend(s) hidden as not suitable for the demo.")

    report_card()

    st.markdown("### Rising right now")
    st.caption("Words furthest above their usual level in the last minute. Not trends yet, just ones to watch.")
    rising = status.get("rising", [])
    if status["warmup_left_min"] > config.WARMUP_MINUTES - 3:
        st.caption("Collecting a few minutes of data first…")
    elif not rising:
        st.caption("Nothing yet.")
    else:
        cols = st.columns(4)
        for i, r in enumerate(rising):
            with cols[i % 4].container(border=True):
                st.markdown(f'<p class="term">{r["term"]}</p>'
                            f'<p class="sub">{r["count"]}/min · usually {r["baseline"]}</p>', unsafe_allow_html=True)
                st.altair_chart(sparkline(history([r["term"]], now, 45)), use_container_width=True)
    st.caption(f"Data up to {now:%H:%M} UTC · refreshes every 15 s")


live()
