import { connection } from "next/server";
import { ObjectId } from "mongodb";
import { getDb } from "@/lib/db";
import { currentUser } from "@/lib/auth";

// "Not a story" / "Useful" from the briefing page: stored with the story's junk signals, so Peak's junk
// filter can learn from journalists' verdicts (feedback always goes to the main database).
export async function POST(req: Request) {
  await connection();
  const { id, kind, replay } = await req.json().catch(() => ({}));
  if (!ObjectId.isValid(id) || !["not_story", "useful"].includes(kind)) {
    return Response.json({ ok: false }, { status: 400 });
  }
  const t = await (await getDb(!!replay)).collection("trends").findOne({ _id: new ObjectId(id) }, { projection: { title: 1, junk_check: 1 } });
  if (!t) return Response.json({ ok: false }, { status: 404 });
  // only logged-in journalists' votes teach the junk filter (one per account per story); anonymous votes are
  // kept for us to read, so a few people on different devices can't retrain it
  const user = await currentUser();
  const ip = req.headers.get("x-forwarded-for")?.split(",")[0] ?? "web";
  await (await getDb(false)).collection("feedback").updateOne(
    { trend_id: t._id, chat: user ? `user:${user._id}` : `web:${ip}` },
    { $set: { kind, at: new Date(), title: t.title, features: t.junk_check?.features ?? null, from: "website", learn: !!user } },
    { upsert: true });
  return Response.json({ ok: true });
}
