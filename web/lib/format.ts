const TZ = "Europe/London";

export const hm = (d: string | Date) =>
  new Date(d).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: TZ });

export function ago(from: string, now: string) {
  const m = Math.max(0, Math.round((new Date(now).getTime() - new Date(from).getTime()) / 60_000));
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  const h = Math.floor(m / 60);
  return h < 24 ? `${h} h ${m % 60} min ago` : `${Math.floor(h / 24)} d ago`;
}

export function minutesBetween(a: string, b: string) {
  return Math.round((new Date(b).getTime() - new Date(a).getTime()) / 60_000);
}

export const compact = (n: number) =>
  n >= 10_000 ? `${Math.round(n / 1000)}k` : n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n);

export const times = (now: number, normal: number) =>
  normal > 0 ? `${Math.max(1, Math.round(now / normal))}×` : "new";

export function withReplay(path: string, replay: boolean) {
  return replay ? `${path}${path.includes("?") ? "&" : "?"}replay=1` : path;
}
