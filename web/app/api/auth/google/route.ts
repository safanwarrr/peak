import { randomBytes } from "node:crypto";
import { cookies } from "next/headers";
import { googleEnabled } from "@/lib/auth";

// Step 1 of "Sign in with Google": send the browser to Google, with a one-time state to check on return
export async function GET(req: Request) {
  const origin = new URL(req.url).origin;
  if (!googleEnabled()) return Response.redirect(`${origin}/login?error=google-off`, 302);
  const state = randomBytes(16).toString("base64url");
  (await cookies()).set("peak_oauth", state, { httpOnly: true, secure: origin.startsWith("https"), sameSite: "lax", path: "/", maxAge: 600 });
  const q = new URLSearchParams({
    client_id: process.env.GOOGLE_CLIENT_ID!, redirect_uri: `${origin}/api/auth/google/callback`,
    response_type: "code", scope: "openid email profile", state, prompt: "select_account",
  });
  return Response.redirect(`https://accounts.google.com/o/oauth2/v2/auth?${q}`, 302);
}
