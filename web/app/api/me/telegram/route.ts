import { randomBytes } from "node:crypto";
import QRCode from "qrcode";
import { currentUser, users } from "@/lib/auth";
import { getDb } from "@/lib/db";

const BOT = "peak_breaking_bot";

// A one-time link (valid 30 min) that connects this account's alerts to whoever opens it in Telegram
export async function POST() {
  const u = await currentUser();
  if (!u) return Response.json({ error: "Log in first." }, { status: 401 });
  const code = randomBytes(18).toString("base64url");
  await (await users()).users.updateOne({ _id: u._id }, { $set: { link: { code, expires: new Date(Date.now() + 30 * 60e3) } } });
  const url = `https://t.me/${BOT}?start=${code}`;
  const svg = await QRCode.toString(url, { type: "svg", margin: 0, color: { dark: "#121210", light: "#00000000" } });
  return Response.json({ url, svg });
}

// Disconnect Telegram: alerts stop until they connect again
export async function DELETE() {
  const u = await currentUser();
  if (!u) return Response.json({ error: "Log in first." }, { status: 401 });
  const db = (await users()).users;
  if (u.telegram) await (await getDb(false)).collection("telegram_subscribers").deleteOne({ _id: u.telegram.chat as never });
  await db.updateOne({ _id: u._id }, { $unset: { telegram: "", link: "" } });
  return Response.json({ ok: true });
}
