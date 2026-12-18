"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { Logo } from "@/components/ui";

// /forgot asks for the email; /reset?code=... (the link from Telegram) sets a new password
export default function ResetForm({ mode }: { mode: "forgot" | "reset" }) {
  const router = useRouter();
  const code = useSearchParams().get("code") ?? "";
  const [value, setValue] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const forgot = mode === "forgot";

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setError(null);
    const r = await fetch(forgot ? "/api/auth/reset" : "/api/auth/reset/confirm", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(forgot ? { email: value } : { code, password: value }),
    }).catch(() => null);
    const d = await r?.json().catch(() => ({}));
    setBusy(false);
    if (!r?.ok) return setError(d?.error ?? "Something went wrong. Try again.");
    if (forgot) setMsg(d.message);
    else router.replace("/account");
  };

  const field = "w-full rounded-xl border border-line bg-paper px-4 py-3 text-base outline-none transition focus:border-ink/50";
  return (
    <main className="flex min-h-dvh flex-col items-center px-5 py-6">
      <div className="w-full max-w-md"><Logo replay={false} /></div>
      <div className="rise-in mt-12 w-full max-w-md md:mt-20">
        <h1 className="text-4xl font-black tracking-[-0.045em]">{forgot ? "Forgot your password?" : "Choose a new password"}</h1>
        <p className="mt-2 text-muted">
          {forgot ? "Peak sends a reset link to the Telegram you connected." : "You'll be logged in, and logged out everywhere else."}
        </p>
        <div className="mt-8 rounded-3xl border border-line bg-card p-6 shadow-sm">
          {msg ? (
            <p className="text-sm" role="status">{msg}</p>
          ) : (
            <form onSubmit={submit} className="space-y-3">
              <input className={field} type={forgot ? "email" : "password"} placeholder={forgot ? "Email" : "New password (8+ characters)"}
                value={value} onChange={(e) => setValue(e.target.value)} autoComplete={forgot ? "email" : "new-password"}
                minLength={forgot ? undefined : 8} required />
              {error && <p className="rounded-xl bg-signal-soft px-4 py-3 text-sm text-ink" role="alert">{error}</p>}
              <button disabled={busy || (!forgot && !code)} className="w-full rounded-xl bg-ink px-4 py-3 font-semibold text-white transition hover:bg-ink/85 disabled:opacity-50">
                {busy ? "One moment…" : forgot ? "Send reset link" : "Save new password"}
              </button>
            </form>
          )}
        </div>
        <p className="mt-6 text-center text-sm text-muted">
          {forgot ? "No Telegram connected? Make a new account with another email, or ask the Peak team. " : ""}
          <Link href="/login" className="font-semibold text-ink underline underline-offset-4">Back to log in</Link>
        </p>
      </div>
    </main>
  );
}
