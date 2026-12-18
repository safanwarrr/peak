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
          <b className="text-ink">{t.perMin}</b>/min · {times(t.perMin, t.normal)} normal · {compact(t.total)} posts
        </span>}
      </div>
      <span className="mt-3 text-sm font-semibold opacity-0 transition group-hover:opacity-100">Open briefing →</span>
    </Link>
  );
}

function Ticker({ status }: { status: Status }) {
  if (!status.rising.length) return null;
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
          explains each in one line, and tells you if itexplains each in one line, and predicts when it&apos;ll peak.apos;s still growing.
        </p>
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
            ["02", "Spots the rise", "When a word is used far more than normal for two minutes in a row, Peak flags it and AI explains it in one line."],
            ["03", "Predicts the peak", "Peak fits the curve so far and tells you when the story will be at its busiest, then grades itself."],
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
