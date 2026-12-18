"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import type { Status, TrendSummary } from "@/lib/types";
import { withReplay } from "@/lib/format";

// Fetch JSON now and again every `ms`, keeping the last good answer if a request fails
export function usePoll<T>(url: string, ms = 10_000) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const r = await fetch(url, { cache: "no-store" });
        if (!r.ok) throw new Error(String(r.status));
        const j = (await r.json()) as T;
        if (alive) { setData(j); setError(false); }
      } catch { if (alive) setError(true); }
    };
    load();
    const t = setInterval(load, ms);
    return () => { alive = false; clearInterval(t); };
  }, [url, ms]);
  return { data, error };
}

export function useReplay() {
  return useSearchParams().get("replay") === "1";
}

const STATE: Record<TrendSummary["state"], { label: string; cls: string; arrow: string }> = {
  Growing: { label: "Still growing", cls: "bg-signal text-white", arrow: "↑" },
  Steady: { label: "Holding steady", cls: "bg-ink text-white", arrow: "→" },
  Slowing: { label: "Slowing down", cls: "bg-line text-ink", arrow: "↓" },
  Over: { label: "Over", cls: "bg-line text-muted", arrow: "✓" },
};

export function StateChip({ state }: { state: TrendSummary["state"] }) {
  const s = STATE[state];
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider ${s.cls}`}>
      <span aria-hidden>{s.arrow}</span>{s.label}
    </span>
  );
}

export function CategoryTag({ category }: { category: string }) {
  return <span className="text-[11px] font-medium uppercase tracking-wider text-muted">{category}</span>;
}

export function LiveBadge({ status }: { status: Status | null | undefined }) {
  const mode = status === undefined ? "Connecting" : status?.mode ?? "Offline";
  const on = mode === "Live" || mode === "Replay";
  return (
    <span className="inline-flex items-center gap-2 rounded-full border border-line bg-card px-3 py-1.5 text-xs font-medium">
      <span className={`h-2 w-2 rounded-full ${on ? "bg-signal pulse" : mode === "Warming up" ? "bg-amber-400" : "bg-faint"}`} />
      {mode}
      {status && on && <span className="num text-muted">· {Math.round(status.postsPerSec)} posts/s</span>}
      {status?.alertsPaused && <span className="text-signal">· Alerts paused</span>}
    </span>
  );
}

export function Logo({ replay }: { replay: boolean }) {
  return (
    <Link href={withReplay("/", replay)} className="text-2xl font-black tracking-[-0.06em]">
      Peak<span className="text-signal">.</span>
    </Link>
  );
}
