import { connection } from "next/server";
import { ObjectId } from "mongodb";
import { getDb } from "@/lib/db";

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
  const ip = req.headers.get("x-forwarded-for")?.split(",")[0] ?? "web";
  await (await getDb(false)).collection("feedback").updateOne(
    { trend_id: t._id, chat: `web:${ip}` },
    { $set: { kind, at: new Date(), title: t.title, features: t.junk_check?.features ?? null, from: "website" } },
    { upsert: true });
  return Response.json({ ok: true });
}
