import { checkPassword, startSession, users, validEmail } from "@/lib/auth";

export async function POST(req: Request) {
  const { email, password } = await req.json().catch(() => ({}));
  const wrong = Response.json({ error: "Wrong email or password." }, { status: 401 });
  if (!validEmail(email) || typeof password !== "string") return wrong;
  const user = await (await users()).users.findOne({ email: email.trim().toLowerCase() });
  if (!user?.password) {
    return user?.google_sub
      ? Response.json({ error: "This account signs in with Google: use the Google button." }, { status: 401 })
      : wrong;
  }
  if (!(await checkPassword(password, user.password))) return wrong;
  await startSession(user._id);
  return Response.json({ ok: true });
}
