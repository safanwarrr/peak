import { hashPassword, startSession, users, validEmail, DEFAULT_SETTINGS } from "@/lib/auth";

export async function POST(req: Request) {
  const { email, password, name } = await req.json().catch(() => ({}));
  if (!validEmail(email)) return Response.json({ error: "That doesn't look like an email address." }, { status: 400 });
  if (typeof password !== "string" || password.length < 8 || password.length > 200)
    return Response.json({ error: "Use a password of at least 8 characters." }, { status: 400 });
  const { users: u } = await users();
  try {
    const r = await u.insertOne({
      email: email.trim().toLowerCase(), name: typeof name === "string" ? name.trim().slice(0, 80) || undefined : undefined,
      password: await hashPassword(password), created_at: new Date(), settings: { ...DEFAULT_SETTINGS },
    } as never);
    await startSession(r.insertedId);
    return Response.json({ ok: true });
  } catch (e) {
    if ((e as { code?: number }).code === 11000)
      return Response.json({ error: "There's already an account with that email. Log in instead." }, { status: 409 });
    throw e;
  }
}
