"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Logo } from "@/components/ui";
import type { PublicUser } from "@/lib/auth";

const LEVELS = [
  { q: 0.01, name: "Only the sure ones", about: "Just the stories Peak is most sure about. Fewest alerts, almost no false alarms." },
  { q: 0.1, name: "More", about: "Smaller stories too. More alerts, and more false alarms." },
  { q: 0.25, name: "Everything", about: "Anything that might be rising. You'll miss the least, but expect noise." },
];

export default function Account() {
  const router = useRouter();
  const [user, setUser] = useState<PublicUser | null>(null);

  const load = useCallback(() =>
    fetch("/api/me", { cache: "no-store" }).then((r) => r.json()).then((d) => {
      if (!d.user) router.replace("/login");
      else setUser(d.user);
    }).catch(() => {}), [router]);
  useEffect(() => {
    fetch("/api/me", { cache: "no-store" }).then((r) => r.json()).then((d) => {
      if (!d.user) router.replace("/login");
      else setUser(d.user);
    }).catch(() => {});
  }, [router]);

  const change = async (body: object) => {
    const r = await fetch("/api/me", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const d = await r.json().catch(() => ({}));
    if (d.user) setUser(d.user);
    return r.ok ? null : (d.error as string) ?? "Couldn't save that. Try again.";
  };

  const logout = async () => {
    await fetch("/api/auth/logout", { method: "POST" });
    router.replace("/");
  };

  const remove = async () => {
    if (!window.confirm("Delete your Peak account? Your settings, your Telegram link and your taps are wiped, and this can't be undone.")) return;
    const r = await fetch("/api/me", { method: "DELETE", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ confirm: "delete" }) });
    if (r.ok) router.replace("/");
  };

  if (!user) return <main className="min-h-dvh" />;
  return (
    <main className="mx-auto w-full max-w-3xl px-5 pb-20 md:px-8">
      <header className="flex items-center justify-between py-5">
        <Logo replay={false} />
        <div className="flex items-center gap-4 text-sm">
          <Link href="/" className="text-muted hover:text-ink">Breaking now</Link>
          <button onClick={logout} className="text-muted hover:text-ink">Log out</button>
        </div>
      </header>

      <div className="rise-in mt-6">
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-signal">Your alerts</p>
        <h1 className="mt-2 text-4xl font-black tracking-[-0.045em] [overflow-wrap:anywhere] md:text-5xl">
          {user.name ? `Hi ${user.name.split(" ")[0]}.` : "Your Peak."}
        </h1>
        <p className="mt-2 text-muted">Choose what Peak sends you. Changes apply to the next alert.</p>
      </div>

      <div className="mt-10 space-y-5">
        <Telegram user={user} reload={load} />
        <Sensitivity key={user.settings.sensitivity} value={user.settings.sensitivity} change={change} />
        <Topics topics={user.settings.topics} change={change} />
        <Outlets outlets={user.settings.outlets} change={change} />
      </div>
      <p className="mt-10 text-center text-xs text-faint [overflow-wrap:anywhere]">Signed in as {user.email}</p>
      <p className="mt-3 text-center text-xs">
        <button onClick={remove} className="text-faint underline underline-offset-4 hover:text-signal">Delete my account</button>
      </p>
    </main>
  );
}

function Card({ step, title, about, children }: { step: string; title: string; about: string; children: React.ReactNode }) {
  return (
    <section className="rounded-3xl border border-line bg-card p-6 shadow-sm md:p-8">
      <p className="num text-xs text-faint">{step}</p>
      <h2 className="mt-1 text-xl font-bold tracking-tight">{title}</h2>
      <p className="mt-1 text-sm text-muted">{about}</p>
      <div className="mt-5">{children}</div>
    </section>
  );
}

function Telegram({ user, reload }: { user: PublicUser; reload: () => Promise<void> }) {
  const [link, setLink] = useState<{ url: string; svg: string } | null>(null);
  const connected = user.telegram.connected;

  // while the QR code is showing, check every few seconds whether they've connected
  useEffect(() => {
    if (!link || connected) return;
    const t = setInterval(reload, 3000);
    return () => clearInterval(t);
  }, [link, connected, reload]);

  const make = async () => setLink(await fetch("/api/me/telegram", { method: "POST" }).then((r) => r.json()));
  const disconnect = async () => {
    if (!confirm("Stop getting Peak alerts on Telegram?")) return;
    await fetch("/api/me/telegram", { method: "DELETE" });
    reload();
  };

  if (connected) {
    return (
      <Card step="01" title="Telegram" about="Peak messages you here the moment a story starts rising.">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-paper px-4 py-3">
          <span className="flex items-center gap-2 font-semibold">
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-live text-xs text-white">✓</span>
            Connected{user.telegram.name ? ` as ${user.telegram.name}` : ""}
          </span>
          <button onClick={disconnect} className="text-sm text-muted underline underline-offset-4 hover:text-ink">Disconnect</button>
        </div>
      </Card>
    );
  }
  return (
    <Card step="01" title="Connect Telegram" about="Alerts arrive as Telegram messages. Connect once and you're set.">
      {!link || connected ? (
        <button onClick={make} className="rounded-xl bg-ink px-5 py-3 font-semibold text-white transition hover:bg-ink/85">
          Connect Telegram
        </button>
      ) : (
        <div className="flex flex-col items-center gap-6 md:flex-row md:items-start">
          <div className="shrink-0 rounded-2xl border border-line bg-white p-4 pointer-coarse:hidden">
            <div className="h-44 w-44" dangerouslySetInnerHTML={{ __html: link.svg }} />
          </div>
          <ol className="space-y-3 text-sm">
            <li className="pointer-coarse:hidden">Scan this code with your phone&apos;s camera. (Telegram on this computer?{" "}
              <a href={link.url} className="font-semibold text-signal underline underline-offset-4">Open it here</a>.)</li>
            <li className="hidden pointer-coarse:list-item">
              <a href={link.url} className="inline-block rounded-xl bg-ink px-5 py-3 font-semibold text-white">Open Telegram</a></li>
            <li>Tap <b>Start</b> in Telegram. This page updates by itself.</li>
            <li className="flex items-center gap-2 text-muted">
              <span className="h-2 w-2 rounded-full bg-amber-400 pulse" /> Waiting for Telegram… (the link works for 30 minutes)
            </li>
            <li className="text-xs text-faint">No Telegram yet? It&apos;s free from your app store.</li>
          </ol>
        </div>
      )}
    </Card>
  );
}

function Sensitivity({ value, change }: { value: number; change: (b: object) => Promise<string | null> }) {
  const idx = Math.max(0, LEVELS.findIndex((l) => l.q === value));
  const [i, setI] = useState(idx);
  const level = LEVELS[i];
  return (
    <Card step="02" title="How many alerts?" about="Slide right for more stories, left for only the surest ones.">
      <input type="range" min={0} max={2} step={1} value={i} aria-label="Alert sensitivity"
        onChange={(e) => setI(Number(e.target.value))}
        onPointerUp={() => change({ sensitivity: LEVELS[i].q })} onKeyUp={() => change({ sensitivity: LEVELS[i].q })}
        className="w-full accent-signal" />
      <div className="mt-1 flex justify-between text-xs text-muted">
        {LEVELS.map((l, j) => <span key={l.q} className={j === i ? "font-semibold text-ink" : ""}>{l.name}</span>)}
      </div>
      <p className="mt-4 rounded-2xl bg-paper px-4 py-3 text-sm"><b>{level.name}:</b> {level.about}</p>
    </Card>
  );
}

function AddBox({ placeholder, button, onAdd }: { placeholder: string; button: string; onAdd: (v: string) => Promise<string | null> }) {
  const [v, setV] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <form className="mt-4" onSubmit={async (e) => {
      e.preventDefault();
      if (!v.trim()) return;
      setBusy(true);
      const er = await onAdd(v);
      setBusy(false);
      setErr(er);
      if (!er) setV("");
    }}>
      <div className="flex gap-2">
        <input value={v} onChange={(e) => setV(e.target.value)} placeholder={placeholder}
          className="min-w-0 flex-1 rounded-xl border border-line bg-paper px-4 py-2.5 outline-none focus:border-ink/50" />
        <button disabled={busy} className="rounded-xl bg-ink px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">{busy ? "…" : button}</button>
      </div>
      {err && <p className="mt-2 text-sm text-signal" role="alert">{err}</p>}
    </form>
  );
}

function Chips({ items, remove }: { items: string[]; remove: (i: number) => void }) {
  return (
    <div className="flex flex-wrap gap-2">
      {items.map((t, i) => (
        <span key={t + i} className="inline-flex max-w-full items-center gap-2 rounded-full border border-line bg-paper py-1.5 pl-3.5 pr-2 text-sm [overflow-wrap:anywhere]">
          {t}
          <button onClick={() => remove(i)} aria-label={`Remove ${t}`} className="flex h-5 w-5 items-center justify-center rounded-full text-muted hover:bg-line hover:text-ink">✕</button>
        </span>
      ))}
    </div>
  );
}

function Topics({ topics, change }: { topics: { text: string }[]; change: (b: object) => Promise<string | null> }) {
  return (
    <Card step="03" title="Your topics" about="Only get stories on these. Peak matches by meaning, not exact words, and learns from your 'Useful' and 'Not my beat' taps.">
      {topics.length ? <Chips items={topics.map((t) => t.text)} remove={(i) => change({ removeTopic: i })} />
        : <p className="text-sm text-muted">No topics yet, so you get every story.</p>}
      <AddBox placeholder="e.g. UK politics, Premier League, climate" button="Add" onAdd={(v) => change({ addTopic: v })} />
    </Card>
  );
}

function Outlets({ outlets, change }: { outlets: { name: string; handle: string }[]; change: (b: object) => Promise<string | null> }) {
  return (
    <Card step="04" title="Outlets to watch" about="Alerts say whether Reuters, AP, the Guardian, Sky News and 14 others have posted the story yet. Add your own, like your newsroom or rivals.">
      {outlets.length ? <Chips items={outlets.map((o) => o.name)} remove={(i) => change({ removeOutlet: i })} />
        : <p className="text-sm text-muted">Just the 18 big outlets for now.</p>}
      <AddBox placeholder="Bluesky handle, e.g. bbcnewsnight.bsky.social" button="Add" onAdd={(v) => change({ addOutlet: v })} />
    </Card>
  );
}
