export type Point = { t: string; n: number };

export type Forecast = {
  at: string; lo: string; hi: string; moreLo: number; moreHi: number; confident: boolean;
};

export type TrendSummary = {
  id: string;
  title: string;
  oneLine: string;
  category: string;
  state: "Rising" | "Peaking" | "Fading" | "Peaked" | "New";
  since: string;            // when Peak flagged it
  peakedAt: string | null;  // set once it has finished
  words: string[];
  perMin: number;           // posts per minute right now (last 3 min average)
  normal: number;           // usual posts per minute before it took off
  total: number;            // posts since it was flagged
  forecast: Forecast | null;
  series: Point[];          // posts per minute, last 90 minutes
  coverage: Coverage[] | null; // news outlets that have posted it (null: not checked yet)
};

export type Coverage = { outlet: string; time: string; text: string; url: string };

export type Post = {
  text: string; url: string; time: string;
  name: string; handle: string; avatar: string | null; likes: number; reposts: number;
};

export type TrendDetail = TrendSummary & { sentence: string | null; posts: Post[]; sample: string[] };

export type Status = {
  mode: "Live" | "Replay" | "Warming up" | "Offline";
  now: string; postsPerSec: number; startedAt: string;
  rising: { term: string; count: number; times: number }[];
};
