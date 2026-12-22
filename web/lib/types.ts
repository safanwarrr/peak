export type Point = { t: string; n: number };

export type TrendSummary = {
  id: string;
  title: string;
  oneLine: string;
  category: string;
  state: "Growing" | "Steady" | "Slowing" | "Over";  // from the last 10 minutes of posts
  change: number | null;    // % change: last 5 min vs the 5 before
  since: string;            // when Peak flagged it
  peakedAt: string | null;  // its busiest minute so far, shown once it is slowing down
  words: string[];
  perMin: number;           // posts per minute right now (last 3 min average)
  normal: number;           // usual posts per minute before it took off
  total: number | null;     // posts since it was flagged (null once those counts have expired)
  series: Point[];          // posts per minute, last 90 minutes
  coverage: Coverage[] | null; // news outlets that have posted it (null: not checked yet)
};

export type Coverage = { outlet: string; time: string; text: string; url: string };

export type Post = {
  text: string; url: string; time: string;
  name: string; handle: string; avatar: string | null; likes: number; reposts: number;
};

export type TrendDetail = TrendSummary & {
  sentence: string | null; posts: Post[]; sample: string[];
  firstPost: Post | null;   // the earliest post Peak saw using the story's words (from its last 30 minutes)
  campaign: boolean;        // many near-identical posts: a possible coordinated campaign
};

export type Status = {
  mode: "Live" | "Replay" | "Warming up" | "Offline";
  now: string; postsPerSec: number; startedAt: string; alertsPaused: boolean;
  rising: { term: string; count: number; times: number }[];
};
