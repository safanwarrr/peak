import type { Forecast, Point } from "@/lib/types";
import { hm } from "@/lib/format";

type Props = {
  series: Point[];
  normal: number;
  since: string;
  now: string;
  forecast: Forecast | null;
  peakedAt?: string | null;
  height?: number;
  labels?: boolean;
  id: string;
};

const W = 1000;

// 3-minute average, so the line shows the shape people feel, not every random wiggle
function smooth(xs: number[]) {
  return xs.map((_, i) => {
    const w = xs.slice(Math.max(0, i - 1), i + 2);
    return w.reduce((a, b) => a + b, 0) / w.length;
  });
}

export default function TrendChart({ series, normal, since, now, forecast, peakedAt, height = 140, labels = true, id }: Props) {
  if (!series.length) return <div style={{ height }} />;
  const t0 = new Date(series[0].t).getTime();
  const tNow = new Date(now).getTime();
  const tEnd = Math.max(tNow, forecast ? new Date(forecast.hi).getTime() + 3 * 60_000 : 0, new Date(series.at(-1)!.t).getTime());
  const x = (t: number) => ((t - t0) / Math.max(1, tEnd - t0)) * W;
  const ys = smooth(series.map((p) => p.n));
  const top = Math.max(...ys, normal * 2, 4) * 1.15;
  const H = 100;
  const y = (v: number) => H - (v / top) * H;

  const pts = series.map((p, i) => [x(new Date(p.t).getTime()), y(ys[i])] as const);
  const line = pts.map(([a, b], i) => `${i ? "L" : "M"}${a.toFixed(1)},${b.toFixed(1)}`).join(" ");
  const area = `${line} L${pts.at(-1)![0].toFixed(1)},${H} L${pts[0][0].toFixed(1)},${H} Z`;
  const [nx, ny] = pts.at(-1)!;
  const pct = (v: number, of: number) => `${(v / of) * 100}%`;
  const flagX = x(new Date(since).getTime());
  const peakX = peakedAt ? x(new Date(peakedAt).getTime()) : null;

  return (
    <div>
      <div className="relative" style={{ height }}>
        <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="absolute inset-0 h-full w-full overflow-visible">
          <defs>
            <linearGradient id={`g-${id}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--color-signal)" stopOpacity="0.28" />
              <stop offset="100%" stopColor="var(--color-signal)" stopOpacity="0" />
            </linearGradient>
          </defs>
          {forecast && (
            <rect x={x(new Date(forecast.lo).getTime())} y={0} height={H}
              width={Math.max(4, x(new Date(forecast.hi).getTime()) - x(new Date(forecast.lo).getTime()))}
              fill="var(--color-calm)" opacity="0.1" />
          )}
          {forecast && (
            <line x1={x(new Date(forecast.at).getTime())} x2={x(new Date(forecast.at).getTime())} y1={0} y2={H}
              stroke="var(--color-calm)" strokeWidth="2" vectorEffect="non-scaling-stroke" />
          )}
          <line x1={0} x2={W} y1={y(normal)} y2={y(normal)} stroke="var(--color-faint)" strokeWidth="1"
            strokeDasharray="4 4" vectorEffect="non-scaling-stroke" />
          <line x1={flagX} x2={flagX} y1={0} y2={H} stroke="var(--color-ink)" strokeOpacity="0.35" strokeWidth="1"
            strokeDasharray="2 3" vectorEffect="non-scaling-stroke" />
          {peakX !== null && (
            <line x1={peakX} x2={peakX} y1={0} y2={H} stroke="var(--color-ink)" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
          )}
          <path d={area} fill={`url(#g-${id})`} />
          <path d={line} fill="none" stroke="var(--color-signal)" strokeWidth="2.25" strokeLinejoin="round"
            vectorEffect="non-scaling-stroke" />
        </svg>
        {labels && (
          <span className="num absolute top-0 -translate-x-1/2 -translate-y-full whitespace-nowrap rounded bg-card px-1 pb-1 text-[11px] text-muted"
            style={{ left: pct(flagX, W) }}>spotted {hm(since)}</span>
        )}
        {labels && peakX !== null && Math.abs(peakX - flagX) > 120 && (
          <span className="num absolute top-0 -translate-x-1/2 -translate-y-full whitespace-nowrap rounded bg-card px-1 pb-1 text-[11px] font-semibold"
            style={{ left: pct(peakX, W) }}>peaked {hm(peakedAt!)}</span>
        )}
        <span className="absolute h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-signal ring-2 ring-card pulse"
          style={{ left: pct(nx, W), top: pct(ny, H) }} />
      </div>
      {labels && (
        <div className="num relative mt-2 h-4 text-[11px] text-muted">
          <span className="absolute left-0">{hm(series[0].t)}</span>
          {forecast ? (
            <span className="absolute -translate-x-1/2 whitespace-nowrap text-calm" style={{ left: pct(x(new Date(forecast.at).getTime()), W) }}>
              peak ~{hm(forecast.at)}
            </span>
          ) : (
            <span className="absolute right-0">{hm(now)}</span>
          )}
        </div>
      )}
    </div>
  );
}
