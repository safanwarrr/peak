import { connection } from "next/server";
import { getTrend } from "@/lib/data";

export async function GET(req: Request, ctx: { params: Promise<{ id: string }> }) {
  await connection();
  const { id } = await ctx.params;
  const replay = new URL(req.url).searchParams.get("replay") === "1";
  return Response.json(await getTrend(replay, id));
}
