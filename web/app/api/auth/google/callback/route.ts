import { cookies } from "next/headers";
import { startSession, users, DEFAULT_SETTINGS } from "@/lib/auth";

// Step 2: Google sends the browser back with a code; swap it for the person's verified email
export async function GET(req: Request) {
  const url = new URL(req.url);
  const fail = (why: string) => Response.redirect(`${url.origin}/login?error=${why}`, 302);
  const jar = await cookies();
  const state = jar.get("peak_oauth")?.value;
  jar.delete("peak_oauth");
  const code = url.searchParams.get("code");
  if (!code || !state || state !== url.searchParams.get("state")) return fail("google");

  const tok = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST",
    body: new URLSearchParams({
      code, client_id: process.env.GOOGLE_CLIENT_ID!, client_secret: process.env.GOOGLE_CLIENT_SECRET!,
      redirect_uri: `${url.origin}/api/auth/google/callback`, grant_type: "authorization_code",
    }),
  }).then((r) => r.json()).catch(() => null);
  if (!tok?.access_token) return fail("google");
  const me = await fetch("https://openidconnect.googleapis.com/v1/userinfo", {
    headers: { Authorization: `Bearer ${tok.access_token}` },
  }).then((r) => r.json()).catch(() => null);
  if (!me?.sub || !me.email || !me.email_verified) return fail("google");

  const { users: u } = await users();
  const email = String(me.email).toLowerCase();
  // same person if Google says it's their verified email: link it to an existing email account
  let user = await u.findOne({ $or: [{ google_sub: me.sub }, { email }] });
  if (user) {
    if (!user.google_sub) await u.updateOne({ _id: user._id }, { $set: { google_sub: me.sub } });
  } else {
    const r = await u.insertOne({ email, name: me.name, google_sub: me.sub, created_at: new Date(), settings: { ...DEFAULT_SETTINGS } } as never);
    user = await u.findOne({ _id: r.insertedId });
  }
  await startSession(user!._id);
  return Response.redirect(`${url.origin}/account`, 302);
}
