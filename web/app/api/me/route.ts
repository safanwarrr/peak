import { COOKIE, currentUser, endAllSessions, googleEnabled, publicUser, users, DEFAULT_SETTINGS, type Outlet } from "@/lib/auth";
import { cookies } from "next/headers";
import { getDb } from "@/lib/db";

// The logged-in journalist's account and alert settings
export async function GET() {
  const u = await currentUser();
  return Response.json({ user: u ? publicUser(u) : null, googleEnabled: googleEnabled() });
}

const LEVELS = [0.01, 0.1, 0.25];

async function resolve(handle: string): Promise<Outlet | null> {
  const h = handle.trim().replace(/^@/, "").replace(/^https?:\/\/bsky\.app\/profile\//, "").replace(/\/$/, "").toLowerCase();
  if (!/^[a-z0-9.:-]{3,253}$/.test(h)) return null;
  const r = await fetch(`https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor=${encodeURIComponent(h)}`).catch(() => null);
  if (!r?.ok) return null;
  const d = await r.json();
  return { handle: d.handle, did: d.did, name: d.displayName || d.handle };
}

// One change at a time: {sensitivity} | {addTopic} | {removeTopic: index} | {addOutlet: handle} | {removeOutlet: index}
export async function PATCH(req: Request) {
  const u = await currentUser();
  if (!u) return Response.json({ error: "Log in first." }, { status: 401 });
  const body = await req.json().catch(() => ({}));
  const { users: col } = await users();
  const s = { ...DEFAULT_SETTINGS, ...u.settings };
  if (LEVELS.includes(body.sensitivity)) s.sensitivity = body.sensitivity;
  else if (typeof body.addTopic === "string") {
    const text = body.addTopic.trim().slice(0, 60);
    if (!text) return Response.json({ error: "Type a topic first." }, { status: 400 });
    if (s.topics.length >= 20) return Response.json({ error: "That's the most topics you can follow (20)." }, { status: 400 });
    if (!s.topics.some((t) => t.text.toLowerCase() === text.toLowerCase())) s.topics = [...s.topics, { text }];
  } else if (Number.isInteger(body.removeTopic)) s.topics = s.topics.filter((_, i) => i !== body.removeTopic);
  else if (typeof body.addOutlet === "string") {
    const o = await resolve(body.addOutlet);
    if (!o) return Response.json({ error: "Couldn't find that Bluesky account. Try its handle, e.g. bbcnewsnight.bsky.social" }, { status: 400 });
    if (s.outlets.length >= 20) return Response.json({ error: "That's the most outlets you can add (20)." }, { status: 400 });
    if (!s.outlets.some((x) => x.did === o.did)) s.outlets = [...s.outlets, o];
  } else if (Number.isInteger(body.removeOutlet)) s.outlets = s.outlets.filter((_, i) => i !== body.removeOutlet);
  else return Response.json({ error: "Nothing to change." }, { status: 400 });
  // topics keep any meaning-vectors the alert worker already worked out for them
  const old = new Map((u.settings?.topics ?? []).map((t) => [t.text, t]));
  s.topics = s.topics.map((t) => old.get(t.text) ?? t);
  await col.updateOne({ _id: u._id }, { $set: { settings: s } });
  return Response.json({ user: publicUser({ ...u, settings: s }) });
}

// "Delete my account": wipes the account, its logins, its Telegram link and its saved taps
export async function DELETE(req: Request) {
  const u = await currentUser();
  if (!u) return Response.json({ error: "Log in first." }, { status: 401 });
  const { confirm } = await req.json().catch(() => ({}));
  if (confirm !== "delete") return Response.json({ error: "Confirm first." }, { status: 400 });
  const db = await getDb(false);
  if (u.telegram) {
    await db.collection("telegram_subscribers").deleteOne({ _id: u.telegram.chat as never });
    await db.collection("feedback").deleteMany({ chat: u.telegram.chat });
  }
  await db.collection("telegram_subscribers").deleteMany({ user_id: u._id });
  await endAllSessions(u._id);
  await (await users()).users.deleteOne({ _id: u._id });
  (await cookies()).delete(COOKIE);
  return Response.json({ ok: true });
}
