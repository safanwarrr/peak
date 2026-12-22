import { ObjectId, type Document } from "mongodb";
import { getDb } from "./db";
import type { Point, Post, Status, TrendDetail, TrendSummary } from "./types";

const MIN = 60_000;
const iso = (d: Date | string | null | undefined) => (d ? new Date(d).toISOString() : null);

export async function getStatus(replay: boolean): Promise<Status | null> {
  const db = await getDb(replay);
  const s = await db.collection("status").findOne({ _id: "worker" as unknown as ObjectId });
  if (!s) return null;
  const stale = Date.now() - new Date(s.updated_at).getTime() > 150_000;
  const mode = stale ? "Offline" : s.warming_up ? "Warming up" : s.replay ? "Replay" : "Live";
  // the bot writes {ok: false} after Telegram refuses 3 calls in a row, and {ok: true} once one works again
  const alerts = await (await getDb(false)).collection("status").findOne({ _id: "alerts" as unknown as ObjectId });
  return {
    mode, alertsPaused: !stale && alerts?.ok === false, now: iso(s.minute)!, postsPerSec: s.posts_per_sec ?? 0, startedAt: iso(s.started_at)!,
    rising: (s.rising ?? []).slice(0, 8).map((r: Document) => ({
      term: r.term, count: r.count, times: Math.round((r.count / Math.max(r.baseline, 1)) * 10) / 10,
    })),
  };
}

async function series(replay: boolean, terms: string[], now: Date, minutes: number): Promise<Point[]> {
  const db = await getDb(replay);
  const since = new Date(now.getTime() - (minutes - 1) * MIN);
  const x = new Array(minutes).fill(0);
  const rows = db.collection("term_counts").find(
    { term: { $in: terms }, minute: { $gte: since, $lte: now } }, { projection: { minute: 1, count: 1 } });
  for await (const d of rows) {
    const i = Math.floor((new Date(d.minute).getTime() - since.getTime()) / MIN);
    if (i >= 0 && i < minutes) x[i] += d.count;
  }
  return x.map((n, i) => ({ t: new Date(since.getTime() + i * MIN).toISOString(), n }));
}

// pts: every minute since before the story was spotted (Peak keeps 6 hours of counts); chart: how many minutes to draw
function summarise(t: Document, pts: Point[], chart: number): TrendSummary {
  const resolved = t.status === "resolved";
  const created = new Date(t.created_at).getTime();
  const last3 = pts.slice(-3).map((p) => p.n);
  const covered = pts.length > 0 && new Date(pts[0].t).getTime() <= created;   // do the counts reach back to the start?
  // busiest minute so far (3-minute average)
  const sm = pts.map((_, i) => pts.slice(Math.max(0, i - 1), i + 2).reduce((a, p) => a + p.n, 0) / 3);
  let best = -1;
  pts.forEach((p, i) => { if (new Date(p.t).getTime() >= created && (best < 0 || sm[i] > sm[best])) best = i; });
  // momentum, straight from the post counts (no prediction): is the last 5 minutes clearly different from the
  // 5 before, measured against this story's own minute-to-minute wobble? "Clearly" = 2 wobbles (~95% sure).
  const avg = (a: number[]) => a.reduce((s, v) => s + v, 0) / Math.max(1, a.length);
  const ns = pts.map((p) => p.n);
  const last5 = avg(ns.slice(-5)), prev5 = avg(ns.slice(-10, -5));
  const recent = ns.slice(-20), diffs = recent.slice(1).map((v, i) => v - recent[i]);
  const wobble = Math.max(avg(diffs.map((d) => d * d)) / 2, last5, 1);   // per-minute variance, at least Poisson
  const se = Math.sqrt(2 * wobble / 5);
  let busiest5 = 0;
  for (let i = 0; i + 5 <= ns.length; i++) {
    if (new Date(pts[i + 4].t).getTime() >= created) busiest5 = Math.max(busiest5, avg(ns.slice(i, i + 5)));
  }
  const normal = t.baseline_per_min ?? t.flag?.baseline ?? 0;
  const change = prev5 > 0 ? Math.round((last5 / prev5 - 1) * 100) : null;
  const clearly = (a: number, b: number) => (a - b) / se >= 2;
  const state: TrendSummary["state"] =
    resolved || !clearly(last5, normal) ? "Over"
    : clearly(last5, prev5) ? "Growing"
    : clearly(prev5, last5) || clearly(busiest5, last5) ? "Slowing"
    : "Steady";
  return {
    id: String(t._id), title: t.title, oneLine: (t.one_line ?? "").replaceAll("—", ", "),
    category: t.category ?? "other",
    state, change,
    since: iso(t.created_at)!,
    // once a story is over, use the peak Peak stored; counts older than 6 hours are gone, so never guess from what's left
    peakedAt: state !== "Slowing" && state !== "Over" ? null
      : t.score?.actual_peak ? iso(t.score.actual_peak)
      : covered && best >= 0 ? pts[best].t : null,
    words: t.terms ?? [], perMin: last3.length ? Math.round(last3.reduce((a, b) => a + b, 0) / last3.length) : 0,
    normal: Math.round(normal * 10) / 10,
    total: covered ? pts.filter((p) => new Date(p.t).getTime() >= created).reduce((a, p) => a + p.n, 0) : null,
    series: pts.slice(-chart),
    coverage: Array.isArray(t.coverage)
      ? t.coverage.map((c: { outlet: string; time: Date; text: string; url: string }) =>
          ({ outlet: c.outlet, time: iso(c.time)!, text: c.text, url: c.url }))
      : null,
  };
}

// the website shows only the "sure" stories (1% level); stories from before levels existed have none
const visible = { hidden: { $ne: true }, title: { $nin: [null, ""] },
  $or: [{ level: { $lte: 0.01 } }, { level: { $exists: false } }] };

// minutes from `before` minutes ahead of the story being spotted until now; at most 355 (counts are kept for 6 hours)
const sinceSpotted = (created: Date, now: Date, before: number) =>
  Math.min(355, Math.max(60, Math.ceil((now.getTime() - new Date(created).getTime()) / MIN) + before));

export async function getTrends(replay: boolean) {
  const status = await getStatus(replay);
  if (!status) return { status: null, trends: [] as TrendSummary[] };
  const now = new Date(status.now);
  const db = await getDb(replay);
  const docs = await db.collection("trends").find({
    ...visible,
    $or: [{ status: { $nin: ["resolved", "expired"] } },
          { status: "resolved", resolved_at: { $gte: new Date(now.getTime() - 6 * 60 * MIN) } }],
  }).sort({ last_flag: -1 }).limit(20).toArray();
  // show from 30 minutes before Peak spotted it (at most 90 minutes), so the rise fills the chart
  const winMin = (t: { created_at: Date }) =>
    Math.min(90, Math.max(40, Math.ceil((now.getTime() - new Date(t.created_at).getTime()) / MIN) + 30));
  const trends = await Promise.all(docs.map(async (t) =>
    summarise(t, await series(replay, t.terms ?? [], now, sinceSpotted(t.created_at, now, 30)),
      winMin(t as unknown as { created_at: Date }))));
  const order = { Growing: 0, Steady: 1, Slowing: 2, Over: 3 } as Record<string, number>;
  trends.sort((a, b) => order[a.state] - order[b.state] || b.since.localeCompare(a.since));
  return { status, trends };
}

const postUrl = (uri: string) => {
  const m = uri.match(/^at:\/\/([^/]+)\/app\.bsky\.feed\.post\/(.+)$/);
  return m ? `https://bsky.app/profile/${m[1]}/post/${m[2]}` : "https://bsky.app";
};

// Bluesky's free public API gives each post's author, avatar and likes, so journalists can judge sources
async function enrich(uris: string[]): Promise<Map<string, Document>> {
  const out = new Map<string, Document>();
  if (!uris.length) return out;
  try {
    const q = uris.slice(0, 25).map((u) => `uris=${encodeURIComponent(u)}`).join("&");
    const r = await fetch(`https://public.api.bsky.app/xrpc/app.bsky.feed.getPosts?${q}`,
      { signal: AbortSignal.timeout(4000) });
    if (r.ok) for (const p of (await r.json()).posts ?? []) out.set(p.uri, p);
  } catch { /* offline or slow: fall back to what we stored */ }
  return out;
}

export async function getTrend(replay: boolean, id: string): Promise<{ status: Status | null; trend: TrendDetail | null }> {
  // a broken link still shows Peak's real status (it used to say "Offline" while Peak was live)
  const status = await getStatus(replay);
  if (!ObjectId.isValid(id)) return { status, trend: null };
  const db = await getDb(replay);
  // any explained story can be opened (an alert at the "more" level links here too), not just the listed ones
  const t = await db.collection("trends").findOne({ _id: new ObjectId(id), hidden: { $ne: true }, title: { $nin: [null, ""] } });
  if (!t || !status) return { status, trend: null };
  const now = new Date(status.now);
  const minutes = sinceSpotted(t.created_at, now, 46);
  const summary = summarise(t, await series(replay, t.terms ?? [], now, minutes), Math.min(240, minutes));

  const raw = await db.collection("trend_posts").find({ trend_id: t._id },
    { projection: { text: 1, uri: 1, did: 1, time_us: 1 } }).sort({ time_us: -1 }).limit(80).toArray();
  const seen = new Set<string>();
  const unique = raw.filter((p) => { const k = p.text.slice(0, 80); if (seen.has(k)) return false; seen.add(k); return true; }).slice(0, 25);
  const fp = t.first_post as { uri: string; text: string; time_us: number } | null | undefined;
  const extra = await enrich([...(fp ? [fp.uri] : []), ...unique.map((p) => p.uri)]);
  const toPost = (p: { uri: string; text: string; time_us: number }): Post => {
    const e = extra.get(p.uri);
    return {
      text: e?.record?.text ?? p.text, url: postUrl(p.uri), time: new Date(p.time_us / 1000).toISOString(),
      name: e?.author?.displayName || e?.author?.handle || "Bluesky user",
      handle: e?.author?.handle ?? "", avatar: e?.author?.avatar ?? null,
      likes: e?.likeCount ?? 0, reposts: e?.repostCount ?? 0,
    };
  };
  const posts: Post[] = unique.map((p) => toPost(p as unknown as { uri: string; text: string; time_us: number }));
  const firstPost = fp ? toPost(fp) : null;
  // on-topic first: posts using more of the story's words (phrases count double), then the most shared
  const words: string[] = (t.terms ?? []).map((w: string) => w.toLowerCase());
  const topic = (p: Post) => words.reduce((n, w) => n + (p.text.toLowerCase().includes(w) ? (w.includes(" ") ? 2 : 1) : 0), 0);
  const best = posts.sort((a, b) => topic(b) - topic(a) || b.likes + 2 * b.reposts - (a.likes + 2 * a.reposts));
  const top = topic(best[0] ?? ({ text: "" } as Post));
  const ranked = best.filter((p) => topic(p) >= Math.min(top, 2)).slice(0, 6);

  return { status, trend: { ...summary, sentence: t.status === "resolved" ? t.sentence ?? null : t.ai_sentence ?? t.template_sentence ?? null,
    posts: ranked.filter((p) => p.url !== firstPost?.url), sample: t.sample ?? [], firstPost, campaign: !!t.campaign } };
}
