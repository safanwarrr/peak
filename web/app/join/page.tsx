import QRCode from "qrcode";
import Link from "next/link";
import { Logo } from "@/components/ui";

const BOT = "https://t.me/peak_breaking_bot";

export const metadata = { title: "Join Peak on Telegram" };

// A big QR code for the demo: point a phone camera at the screen, tap Start, and alerts arrive.
export default async function Join() {
  const svg = await QRCode.toString(BOT, { type: "svg", margin: 0, color: { dark: "#121210", light: "#00000000" } });
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center px-6 py-10 text-center">
      <Logo replay={false} />
      <h1 className="mt-8 text-4xl font-black tracking-[-0.045em] md:text-6xl">Get breaking stories on your phone</h1>
      <p className="mt-3 text-lg text-muted">Scan, tap <b className="text-ink">Start</b>, and Peak messages you the moment a story starts rising.</p>
      <div className="mt-10 rounded-[2rem] border border-line bg-card p-8 shadow-sm">
        <div className="h-64 w-64 md:h-80 md:w-80" dangerouslySetInnerHTML={{ __html: svg }} />
      </div>
      <p className="num mt-6 text-sm text-muted">or open <a className="font-semibold text-ink underline" href={BOT}>t.me/peak_breaking_bot</a></p>
      <Link href="/" className="mt-10 text-sm text-muted hover:text-ink">← Breaking now</Link>
    </main>
  );
}
