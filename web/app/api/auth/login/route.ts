import { checkPassword, clientIp, loginFailed, loginSucceeded, loginWait, normEmail, startSession, users, validEmail } from "@/lib/auth";

export async function POST(req: Request) {
  const { email: raw, password } = await req.json().catch(() => ({}));
  const wrong = Response.json({ error: "Wrong email or password." }, { status: 401 });
  if (!validEmail(raw) || typeof password !== "string") return wrong;
  const email = normEmail(raw), ip = clientIp(req);
  const wait = await loginWait(email, ip);
  if (wait) return Response.json({ error: `Too many wrong tries. Wait ${wait} second${wait === 1 ? "" : "s"} and try again.` }, { status: 429 });
  const user = await (await users()).users.findOne({ email });
  if (!user?.password) {
    await loginFailed(email, ip);
    return user?.google_sub
      ? Response.json({ error: "This account signs in with Google: use the Google button." }, { status: 401 })
      : wrong;
  }
  if (!(await checkPassword(password, user.password))) {
    await loginFailed(email, ip);
    return wrong;
  }
  await loginSucceeded(email, ip);
  await startSession(user._id);
  return Response.json({ ok: true });
}
