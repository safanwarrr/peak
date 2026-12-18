import { randomBytes } from "node:crypto";
import { normEmail, tokenHash, users, validEmail } from "@/lib/auth";
import { getDb } from "@/lib/db";

// "Forgot password": a one-time link (30 minutes) sent by the Peak Telegram bot to the account's connected
// chat: free, and no email service needed. The reply never says whether an account exists.
const SAME = { ok: true, message: "If that account has Telegram connected, a reset link is on its way there. It works for 30 minutes." };

async function viaTelegram(chat: number, text: string) {
  const token = process.env.TELEGRAM_BOT_TOKEN;
  if (token) {
    const r = await fetch(`https://api.telegram.org/bot${token}/sendMessage`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat_id: chat, text, link_preview_options: { is_disabled: true } }),
    }).catch(() => null);
    if (r?.ok) return;
  }
  // no bot key on the website: Peak's bot sends it within a few seconds
  await (await getDb(false)).collection("outbox").insertOne({ chat, text, created: new Date() });
}

export async function POST(req: Request) {
  const { email } = await req.json().catch(() => ({}));
  if (!validEmail(email)) return Response.json({ error: "That doesn't look like an email address." }, { status: 400 });
  const { users: u } = await users();
  const user = await u.findOne({ email: normEmail(email) });
  if (user?.telegram?.chat) {
    const code = randomBytes(24).toString("base64url");
    await u.updateOne({ _id: user._id }, { $set: { reset: { hash: tokenHash(code), expires: new Date(Date.now() + 30 * 60e3) } } });
    const link = `${new URL(req.url).origin}/reset?code=${code}`;
    await viaTelegram(user.telegram.chat, `🔑 Someone asked to reset your Peak password. If it was you, open this link within 30 minutes:\n\n${link}\n\nIf it wasn't you, ignore this message: nothing changes.`);
  }
  return Response.json(SAME);
}
