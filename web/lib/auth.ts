import "server-only";
import { createHash, randomBytes, scrypt as scryptCb, timingSafeEqual } from "node:crypto";
import { promisify } from "node:util";
import { cookies } from "next/headers";
import { ObjectId } from "mongodb";
import { getDb } from "@/lib/db";

// Peak accounts: email + password (scrypt, salted) or Google. A login is a random token in an httpOnly
// cookie; the database keeps only its hash, so a leaked database can't be used to log in.
const scrypt = promisify(scryptCb) as (pw: string, salt: Buffer, len: number) => Promise<Buffer>;
export const COOKIE = "peak_session";
const DAYS = 30;

export type Topic = { text: string };
export type Outlet = { handle: string; did: string; name: string };
export type UserDoc = {
  _id: ObjectId;
  email: string;
  name?: string;
  password?: string;
  google_sub?: string;
  created_at: Date;
  settings: { sensitivity: number; topics: Topic[]; outlets: Outlet[] };
  telegram?: { chat: number; name?: string; linked_at: Date };
  link?: { code: string; expires: Date };
  reset?: { hash: string; expires: Date };
};

export const DEFAULT_SETTINGS: UserDoc["settings"] = { sensitivity: 0.01, topics: [], outlets: [] };

let indexed = false;
export async function users() {
  const db = await getDb(false);
  if (!indexed) {
    indexed = true;
    await Promise.all([
      db.collection("users").createIndex({ email: 1 }, { unique: true }),
      db.collection("users").createIndex({ "link.code": 1 }, { sparse: true }),
      db.collection("sessions").createIndex({ expires: 1 }, { expireAfterSeconds: 0 }),
      db.collection("login_fails").createIndex({ expires: 1 }, { expireAfterSeconds: 0 }),
      db.collection("users").createIndex({ "reset.hash": 1 }, { sparse: true }),
    ]).catch(() => { indexed = false; });
  }
  return { users: db.collection<UserDoc>("users"), sessions: db.collection("sessions") };
}

export async function hashPassword(pw: string) {
  const salt = randomBytes(16);
  const key = await scrypt(pw, salt, 64);
  return `scrypt$${salt.toString("base64")}$${key.toString("base64")}`;
}

export async function checkPassword(pw: string, stored?: string) {
  if (!stored?.startsWith("scrypt$")) return false;
  const [, salt, key] = stored.split("$");
  const want = Buffer.from(key, "base64");
  const got = await scrypt(pw, Buffer.from(salt, "base64"), want.length);
  return timingSafeEqual(got, want);
}

export const tokenHash = (t: string) => createHash("sha256").update(t).digest("hex");

export async function startSession(userId: ObjectId) {
  const token = randomBytes(32).toString("base64url");
  const expires = new Date(Date.now() + DAYS * 864e5);
  const { sessions } = await users();
  await sessions.insertOne({ _id: tokenHash(token) as unknown as ObjectId, user_id: userId, expires });
  (await cookies()).set(COOKIE, token, {
    httpOnly: true, secure: process.env.NODE_ENV === "production", sameSite: "lax", path: "/", expires,
  });
}

export async function endSession() {
  const jar = await cookies();
  const token = jar.get(COOKIE)?.value;
  if (token) (await users()).sessions.deleteOne({ _id: tokenHash(token) as unknown as ObjectId });
  jar.delete(COOKIE);
}

export async function currentUser(): Promise<UserDoc | null> {
  const token = (await cookies()).get(COOKIE)?.value;
  if (!token) return null;
  const { users: u, sessions } = await users();
  const s = await sessions.findOne({ _id: tokenHash(token) as unknown as ObjectId, expires: { $gt: new Date() } });
  return s ? u.findOne({ _id: s.user_id }) : null;
}

// emails: look-alike characters made plain (NFKC: a full-width ＠ becomes @), spaces trimmed, lower case
export const normEmail = (e: unknown) => (typeof e === "string" ? e.normalize("NFKC").trim().toLowerCase() : "");
export const validEmail = (e: unknown): e is string =>
  typeof e === "string" && e.length <= 200 && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(normEmail(e));

export function passwordProblem(pw: unknown) {
  if (typeof pw !== "string" || pw.length < 8) return "Use a password of at least 8 characters.";
  if (pw.length > 200) return "Use a password of at most 200 characters.";
  return null;
}

// end every login of a user (after a password reset or account deletion)
export async function endAllSessions(userId: ObjectId) {
  await (await users()).sessions.deleteMany({ user_id: userId });
}

/* Password guesses: exponential backoff per (email, internet address). Each wrong guess doubles the wait
   (1 s, 2 s, 4 s ... up to 15 min); a right one clears it. Not a hard lock-out, so nobody can lock a real
   journalist out on purpose from another device. Records expire by themselves after an hour of quiet. */
const failKey = (email: string, ip: string) => tokenHash(`${email}|${ip}`);
export const clientIp = (req: Request) => req.headers.get("x-forwarded-for")?.split(",")[0].trim() || "local";

export async function loginWait(email: string, ip: string) {
  const db = await getDb(false);
  const f = await db.collection("login_fails").findOne({ _id: failKey(email, ip) as unknown as ObjectId });
  const ms = f ? new Date(f.until).getTime() - Date.now() : 0;
  return ms > 0 ? Math.ceil(ms / 1000) : 0;
}

export async function loginFailed(email: string, ip: string) {
  const db = await getDb(false);
  const now = Date.now();
  const f = await db.collection("login_fails").findOneAndUpdate(
    { _id: failKey(email, ip) as unknown as ObjectId }, { $inc: { n: 1 } }, { upsert: true, returnDocument: "after" });
  const n = (f?.n as number) ?? 1;
  const wait = Math.min(2 ** (n - 1), 900) * 1000;
  await db.collection("login_fails").updateOne({ _id: failKey(email, ip) as unknown as ObjectId },
    { $set: { until: new Date(now + wait), expires: new Date(now + 3600e3) } });
}

export async function loginSucceeded(email: string, ip: string) {
  await (await getDb(false)).collection("login_fails").deleteOne({ _id: failKey(email, ip) as unknown as ObjectId });
}

export const googleEnabled = () => !!(process.env.GOOGLE_CLIENT_ID && process.env.GOOGLE_CLIENT_SECRET);

// what the website may see about a user (never the password hash or link code)
export function publicUser(u: UserDoc) {
  return {
    email: u.email,
    name: u.name ?? null,
    hasPassword: !!u.password,
    google: !!u.google_sub,
    settings: { ...DEFAULT_SETTINGS, ...u.settings },
    telegram: u.telegram ? { connected: true, name: u.telegram.name ?? null } : { connected: false, name: null },
  };
}
export type PublicUser = ReturnType<typeof publicUser>;
