export type Point = [number, number | null, string, number, boolean, string];
export type Monitor = {
  created: number;
  id: number;
  name: string;
  url: string;
  state: string;
  active: boolean;
  series: Point[];
  uptime: number | null;
  coverage: number;
  p50: number | null;
  p95: number | null;
  p99: number | null;
  count: number;
  last: number;
  due: number;
  settings: Record<string, any>;
};
export type Datum = Record<string, any>;
export type Overview = {
  monitors: Monitor[];
  agents: Datum[];
  boards: Datum[];
  notifications: Datum[];
  incidents: Datum[];
  now: number;
  start: number;
};
export async function api(
  path: string,
  body?: unknown,
  method = body ? "POST" : "GET",
) {
  const r = await fetch("/api/v1/" + path, {
    method,
    headers: { "X-FicusPulse": "1", "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const j = await r.json().catch(() => ({ detail: "Service unavailable" }));
  if (!r.ok)
    throw Error(
      Array.isArray(j.detail) ? j.detail[0].msg : j.detail || "Request failed",
    );
  return j;
}
export const clock = (ts: number, long = false) =>
  ts
    ? new Date(ts * 1000).toLocaleString("en-GB", {
        ...(long ? { day: "numeric", month: "short" } : {}),
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
export const ms = (n?: number | null) =>
  n == null ? "—" : Math.round(n) + " ms";
export const pct = (n: number | null) =>
  n == null ? "—" : (n === 100 ? 100 : n.toFixed(2)) + "%";
export function quantile(a: number[], q: number) {
  if (!a.length) return null;
  return [...a].sort((a, b) => a - b)[Math.ceil(q * a.length) - 1];
}
export const palette = [
  "#554be8",
  "#15ad98",
  "#f28f40",
  "#dd5882",
  "#3798ea",
  "#9463d9",
];
export const statusLabel: Record<string, string> = {
  up: "Up",
  down: "Down",
  partial: "Partial",
  unknown: "No data",
  paused: "Paused",
};
export function bucket(
  rows: Point[],
  start: number,
  end: number,
  count: number,
) {
  const spans = Array.from({ length: count }, () => ({
    good: 0,
    bad: 0,
    unknown: 0,
    values: [] as number[],
  }));
  const step = (end - start) / count;
  rows.forEach(([ts, n, state, seconds]) => {
    const index = Math.max(0, Math.floor((ts - start) / step));
    for (let i = index; i < count && start + i * step < ts + seconds; i++) {
      const span = spans[i],
        overlap =
          Math.min(ts + seconds, start + (i + 1) * step) -
          Math.max(ts, start + i * step);
      if (overlap <= 0) continue;
      if (state === "unknown") span.unknown += overlap;
      else if (state === "down") span.bad += overlap;
      else span.good += overlap;
      if (n != null && i === index) span.values.push(n);
    }
  });
  return spans.map((item, i) => ({ ...item, ts: start + i * step }));
}
