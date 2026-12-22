"use client";
import Link from "next/link";
import type { Status, TrendSummary } from "@/lib/types";
import { ago, compact, hm, times, withReplay } from "@/lib/format";
import TrendChart from "./TrendChart";
import { CategoryTag, LiveBadge, Logo, StateChip, usePoll, useReplay } from "./ui";

type Data = { status: Status | null; trends: TrendSummary[] };

export function Momentum({ t }: { t: TrendSummary }) {
  const pct = t.change === null ? null : Math.abs(t.change);
  if (t.state === "Growing") return <>Up <b className="num text-signal">{pct}%</b> in the last 5 min</>;
  if (t.state === "Steady") return <>Holding steady</>;
  if (t.state === "Slowing") return <>Slowing down{t.peakedAt && <> · busiest at <b className="num">{hm(t.peakedAt)}</b></>}</>;
  return <span className="text-muted">Over{t.peakedAt && <> · was busiest at <span className="num">{hm(t.peakedAt)}</span></>}</span>;
}

function Card({ t, now, replay, big = false, i }: { t: TrendSummary; now: string; replay: boolean; big?: boolean; i: number }) {
  return (
    <Link href={withReplay(`/t/${t.id}`, replay)}
      className={`rise-in group flex flex-col rounded-3xl border border-line bg-card p-5 transition hover:-translate-y-0.5 hover:border-ink/30 hover:shadow-[0_12px_40px_-20px_rgb(0_0_0/0.35)] ${big ? "md:col-span-2 md:p-7" : ""}`}
      style={{ animationDelay: `${i * 60}ms` }}>
      <div className="flex items-center gap-3">
        <StateChip state={t.state} />
        <CategoryTag category={t.category} />
        {t.coverage && (t.coverage.length === 0
          ? <span className="rounded-full bg-live/10 px-2.5 py-1 text-[11px] font-semibold text-live">No big outlet yet</span>
          : <span className="rounded-full bg-line px-2.5 py-1 text-[11px] font-semibold text-muted">
              {t.coverage[0].outlet} posted it{t.coverage.length > 1 ? ` +${t.coverage.length - 1}` : ""}
            </span>)}
        <span className="num ml-auto text-xs text-muted">{ago(t.since, now)}</span>
      </div>
      <h3 className={`mt-4 font-bold leading-[1.05] tracking-[-0.03em] ${big ? "text-3xl md:text-[2.6rem]" : "text-xl"}`}>{t.title}</h3>
      <p className={`mt-2 text-muted ${big ? "max-w-2xl text-base md:text-lg" : "line-clamp-2 text-sm"}`}>{t.oneLine}</p>
      {t.series.some((p) => p.n > 0) && <div className={big ? "mt-9" : "mt-5"}>
        <TrendChart id={t.id} series={t.series} normal={t.normal} since={t.since} now={now}
          peakedAt={t.peakedAt} height={big ? 170 : 90} labels={big} />
      </div>}
      <div className="mt-4 flex flex-wrap items-end justify-between gap-3 border-t border-line pt-4 text-sm">
        <span><Momentum t={t} /></span>
        {t.series.some((p) => p.n > 0) && <span className="num text-muted">
          <b className="text-ink">{t.perMin}</b>/min · {times(t.perMin, t.normal)} normal{t.total !== null && <> · {compact(t.total)} posts</>}
        </span>}
      </div>
      <span className="mt-3 text-sm font-semibold opacity-0 transition group-hover:opacity-100">Open briefing →</span>
    </Link>
  );
}

function Ticker({ status }: { status: Status }) {
  if (status.mode === "Offline" || status.mode === "Warming up") return null;
  if (!status.rising.length)
    return (
      <div className="border-y border-line bg-card/60 px-6 py-2.5 text-sm text-ink/60">
        All quiet: no word is rising faster than usual right now.
      </div>
    );
  const items = [...status.rising, ...status.rising];
  return (
    <div className="overflow-hidden border-y border-line bg-card/60">
      <div className="ticker flex w-max gap-8 py-2.5 pl-6">
        {items.map((r, i) => (
          <span key={i} className="flex items-center gap-2 text-sm whitespace-nowrap">
            <span className="font-medium">{r.term}</span>
            <span className="num text-xs text-signal">{r.times}×</span>
          </span>
        ))}
      </div>
    </div>
  );
}

const icon = (d: string) => (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    <path d={d} />
  </svg>
);

const FEATURES = [
  { title: "On your phone first", text: "A Telegram message the moment a story starts rising, with a link to its briefing.",
    icon: icon("M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.94 1.94 0 0 0 3.4 0") },
  { title: "Only your beat", text: "Pick topics like \"UK politics\". Peak matches by meaning and learns from your taps.",
    icon: icon("M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 18a6 6 0 1 0 0-12 6 6 0 0 0 0 12zM12 14a2 2 0 1 0 0-4 2 2 0 0 0 0 4z") },
  { title: "Who's covered it yet", text: "See if Reuters, AP, the Guardian, Sky News and 14 more have posted it, plus outlets you add.",
    icon: icon("M4 22h16a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2H8a2 2 0 0 0-2 2v16a2 2 0 0 1-4 0v-9c0-1.1.9-2 2-2h2M18 14h-8M15 18h-5M10 6h8v4h-8z") },
  { title: "You choose how many", text: "Only the surest stories, or everything. Spam and bot posts are filtered out first.",
    icon: icon("M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6") },
];

export default function Home() {
  const replay = useReplay();
  const { data, error } = usePoll<Data>(withReplay("/api/trends", replay));
  const status = data?.status ?? null;
  const live = data?.trends.filter((t) => t.state !== "Over") ?? [];
  const done = data?.trends.filter((t) => t.state === "Over") ?? [];

  return (
    <main className="flex-1">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5 md:px-8">
        <Logo replay={replay} />
        <div className="flex items-center gap-3">
          <Link href="/account" className="rounded-full bg-ink px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-ink/85">
            Get alerts
          </Link>
          <LiveBadge status={data ? status : undefined} />
        </div>
      </header>

      <section className="mx-auto max-w-6xl px-5 pt-8 pb-10 md:px-8 md:pt-14">
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-signal">For newsrooms</p>
        <h1 className="mt-4 max-w-4xl text-[2.6rem] font-black leading-[0.95] tracking-[-0.05em] md:text-7xl">
          Know what&apos;s breaking before it peaks.
        </h1>
        <p className="mt-5 max-w-2xl text-lg text-muted">
          Peak reads every English post on Bluesky as it&apos;s written, spots stories the moment they start rising,
          explains each in one line, and tells you if it&apos;s still growing.
        </p>
        <div className="mt-7 flex flex-wrap items-center gap-x-5 gap-y-3">
          <Link href="/signup" className="group inline-flex items-center gap-2 rounded-full bg-signal px-7 py-4 text-base font-semibold text-white shadow-[0_8px_24px_-8px_rgb(255_74_28/0.7)] transition hover:-translate-y-0.5 hover:bg-signal/90">
            Get alerts free <span aria-hidden className="transition group-hover:translate-x-0.5">→</span>
          </Link>
          <span className="text-sm text-muted">Takes a minute. Alerts arrive on Telegram.</span>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-5 pb-10 md:px-8" aria-label="What you get">
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 sm:gap-3 lg:grid-cols-4">
          {FEATURES.map((f, i) => (
            <div key={f.title} className="rise-in flex gap-4 rounded-3xl border border-line bg-card p-4 sm:block sm:p-5" style={{ animationDelay: `${i * 60}ms` }}>
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl bg-signal-soft text-signal">{f.icon}</span>
              <div>
                <h3 className="font-bold tracking-tight sm:mt-4">{f.title}</h3>
                <p className="mt-0.5 text-sm leading-snug text-muted sm:mt-1 sm:leading-relaxed">{f.text}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {status && <Ticker status={status} />}

      <section className="mx-auto max-w-6xl px-5 py-10 md:px-8">
        <div className="mb-5 flex items-baseline justify-between">
          <h2 className="text-sm font-semibold uppercase tracking-[0.18em]">Breaking now</h2>
          {status && <span className="num text-xs text-muted">updated {hm(status.now)}</span>}
        </div>
        {!data && !error && <div className="grid gap-4 md:grid-cols-2">{[0, 1].map((i) => <div key={i} className="h-72 animate-pulse rounded-3xl bg-line/60" />)}</div>}
        {error && !data && <Empty text="Can't reach Peak's database right now. It will retry on its own." />}
        {data && !status && <Empty text="Peak isn't running yet. Start the reader and stories will appear here." />}
        {status && !live.length && (
          <Empty text={status.mode === "Offline"
            ? `Peak is paused. It last read Bluesky on ${new Date(status.now).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Europe/London" })}, and new stories appear here as soon as it's running again.`
            : status.mode === "Warming up"
            ? "Peak is learning what normal looks like (15 minutes). Stories appear here as they start rising."
            : "Nothing is breaking right now. Peak is watching every post and will flag the next story the moment it starts rising."} />
        )}
        {status && live.length > 0 && (
          <div className="grid gap-4 md:grid-cols-2">
            {live.map((t, i) => <Card key={t.id} t={t} now={status.now} replay={replay} big={i === 0} i={i} />)}
          </div>
        )}
      </section>

      {status && done.length > 0 && (
        <section className="mx-auto max-w-6xl px-5 pb-12 md:px-8">
          <h2 className="mb-5 text-sm font-semibold uppercase tracking-[0.18em] text-muted">{status.mode === "Offline" ? "Last stories before Peak paused" : "Earlier today"}</h2>
          <div className="grid gap-4 md:grid-cols-3">
            {done.map((t, i) => <Card key={t.id} t={t} now={status.now} replay={replay} i={i} />)}
          </div>
        </section>
      )}

      <section className="border-t border-line">
        <div className="mx-auto grid max-w-6xl gap-8 px-5 py-14 md:grid-cols-3 md:px-8">
          {[
            ["01", "Reads everything", "Every English post on Bluesky, about 30 a second, counted word by word in MongoDB Atlas."],
            ["02", "Spots the surprise", "Each word learns its own normal. When one is used far more than its normal allows, Peak flags it, filters out bots, and AI explains it in one line."],
            ["03", "Tells you where it's heading", "Still growing, holding steady or slowing, judged against the story's own ups and downs, plus which outlets have covered it."],
          ].map(([n, h, p]) => (
            <div key={n}>
              <p className="num text-sm text-signal">{n}</p>
              <h3 className="mt-2 text-xl font-bold tracking-[-0.02em]">{h}</h3>
              <p className="mt-2 text-muted">{p}</p>
            </div>
          ))}
        </div>
      </section>
      <footer className="mx-auto w-full max-w-6xl px-5 pb-10 text-xs text-muted md:px-8">
        Peak · Bluesky Jetstream · MongoDB Atlas time series &amp; Vector Search · Voyage AI · Groq
      </footer>
    </main>
  );
}

function Empty({ text }: { text: string }) {
  return (
    <div className="rounded-3xl border border-dashed border-line px-6 py-14 text-center text-muted">
      <span className="mx-auto mb-4 block h-2.5 w-2.5 rounded-full bg-signal pulse" />
      {text}
    </div>
  );
}
