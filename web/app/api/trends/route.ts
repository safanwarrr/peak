import { connection } from "next/server";
import { getTrends } from "@/lib/data";

export async function GET(req: Request) {
  await connection();   // always fresh: trends change every minute
  const replay = new URL(req.url).searchParams.get("replay") === "1";
  return Response.json(await getTrends(replay));
}
