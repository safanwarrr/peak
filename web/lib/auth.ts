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

const tokenHash = (t: string) => createHash("sha256").update(t).digest("hex");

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

export const validEmail = (e: unknown): e is string =>
  typeof e === "string" && e.length <= 200 && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e);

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
