import { MongoClient, Db } from "mongodb";

// One connection per server process (Vercel reuses warm functions, so this is shared between requests).
const g = globalThis as unknown as { _peakClient?: Promise<MongoClient> };

export async function getDb(replay = false): Promise<Db> {
  const uri = process.env.MONGODB_URI;
  if (!uri) throw new Error("MONGODB_URI is not set");
  g._peakClient ??= new MongoClient(uri, { maxPoolSize: 5 }).connect();
  const name = process.env.MONGODB_DB || "peak";
  return (await g._peakClient).db(replay ? `${name}_replay` : name);
}
