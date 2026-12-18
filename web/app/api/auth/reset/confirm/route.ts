import { endAllSessions, hashPassword, passwordProblem, startSession, tokenHash, users } from "@/lib/auth";

export async function POST(req: Request) {
  const { code, password } = await req.json().catch(() => ({}));
  const bad = passwordProblem(password);
  if (bad) return Response.json({ error: bad }, { status: 400 });
  if (typeof code !== "string" || !code) return Response.json({ error: "That reset link isn't complete." }, { status: 400 });
  const { users: u } = await users();
  const user = await u.findOneAndUpdate({ "reset.hash": tokenHash(code), "reset.expires": { $gt: new Date() } },
    { $set: { password: await hashPassword(password) }, $unset: { reset: "" } });
  if (!user) return Response.json({ error: "That reset link has expired or was already used. Ask for a new one." }, { status: 400 });
  await endAllSessions(user._id);   // log out everywhere else, in case someone else had the old password
  await startSession(user._id);
  return Response.json({ ok: true });
}
