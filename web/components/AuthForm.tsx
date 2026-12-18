"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Logo } from "@/components/ui";

const ERRORS: Record<string, string> = {
  google: "Google sign-in didn't work. Try again, or use your email.",
  "google-off": "Google sign-in isn't switched on yet. Use your email for now.",
};

export default function AuthForm({ mode }: { mode: "signup" | "login" }) {
  const router = useRouter();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(ERRORS[params.get("error") ?? ""] ?? null);
  const [busy, setBusy] = useState(false);
  const [google, setGoogle] = useState(false);
  const signup = mode === "signup";

  useEffect(() => {
    fetch("/api/me", { cache: "no-store" }).then((r) => r.json()).then((d) => {
      if (d.user) router.replace("/account");
      setGoogle(!!d.googleEnabled);
    }).catch(() => {});
  }, [router]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const r = await fetch(`/api/auth/${mode}`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(signup ? { email, password, name } : { email, password }),
    }).catch(() => null);
    const d = await r?.json().catch(() => ({}));
    if (r?.ok) router.replace("/account");
    else { setError(d?.error ?? "Something went wrong. Try again."); setBusy(false); }
  };

  const field = "w-full rounded-xl border border-line bg-paper px-4 py-3 text-base outline-none transition focus:border-ink/50";
  return (
    <main className="flex min-h-dvh flex-col items-center px-5 py-6">
      <div className="w-full max-w-md"><Logo replay={false} /></div>
      <div className="rise-in mt-12 w-full max-w-md md:mt-20">
        <h1 className="text-4xl font-black tracking-[-0.045em]">{signup ? "Get breaking stories first" : "Welcome back"}</h1>
        <p className="mt-2 text-muted">
          {signup ? "Make a free account, connect Telegram, and choose which stories reach you." : "Log in to change what Peak sends you."}
        </p>

        <div className="mt-8 rounded-3xl border border-line bg-card p-6 shadow-sm">
          {google && (
            <>
              <a href="/api/auth/google" className="flex w-full items-center justify-center gap-3 rounded-xl border border-line bg-white px-4 py-3 font-semibold transition hover:border-ink/40">
                <GoogleMark /> {signup ? "Sign up with Google" : "Log in with Google"}
              </a>
              <div className="my-5 flex items-center gap-3 text-xs uppercase tracking-wider text-faint">
                <span className="h-px flex-1 bg-line" />or with email<span className="h-px flex-1 bg-line" />
              </div>
            </>
          )}
          <form onSubmit={submit} className="space-y-3">
            {signup && (
              <input className={field} placeholder="Your name (optional)" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" />
            )}
            <input className={field} type="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required />
            <input className={field} type="password" placeholder={signup ? "Password (8+ characters)" : "Password"} value={password}
              onChange={(e) => setPassword(e.target.value)} autoComplete={signup ? "new-password" : "current-password"} minLength={signup ? 8 : undefined} required />
            {error && <p className="rounded-xl bg-signal-soft px-4 py-3 text-sm text-ink" role="alert">{error}</p>}
            {!signup && <p className="text-right text-sm"><Link href="/forgot" className="text-muted underline underline-offset-4 hover:text-ink">Forgot password?</Link></p>}
            <button disabled={busy} className="w-full rounded-xl bg-ink px-4 py-3 font-semibold text-white transition hover:bg-ink/85 disabled:opacity-50">
              {busy ? "One moment…" : signup ? "Create account" : "Log in"}
            </button>
          </form>
        </div>
        <p className="mt-6 text-center text-sm text-muted">
          {signup ? "Already have an account? " : "New to Peak? "}
          <Link href={signup ? "/login" : "/signup"} className="font-semibold text-ink underline underline-offset-4">
            {signup ? "Log in" : "Create an account"}
          </Link>
        </p>
      </div>
    </main>
  );
}

function GoogleMark() {
  return (
    <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden>
      <path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9 3.6l6.7-6.7C35.6 2.5 30.2 0 24 0 14.6 0 6.6 5.4 2.6 13.2l7.8 6C12.3 13.6 17.6 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.1 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.4c-.5 2.9-2.2 5.3-4.6 6.9l7.4 5.7c4.3-4 6.9-9.9 6.9-17.1z" />
      <path fill="#FBBC05" d="M10.4 28.8c-.5-1.5-.8-3.1-.8-4.8s.3-3.3.8-4.8l-7.8-6C1 16.5 0 20.1 0 24s1 7.5 2.6 10.8l7.8-6z" />
      <path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.4-5.7c-2.1 1.4-4.8 2.3-8.5 2.3-6.4 0-11.7-4.1-13.6-9.7l-7.8 6C6.6 42.6 14.6 48 24 48z" />
    </svg>
  );
}
