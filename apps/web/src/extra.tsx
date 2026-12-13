import { useEffect, useState } from "react";
import { api, Datum, ms, Overview, quantile } from "./core";

export function Heatmap({ data }: { data: Overview }) {
  const grid = Array.from({ length: 7 }, () =>
    Array.from({ length: 24 }, () => [] as number[]),
  );
  const [detail, select] = useState("Choose an hour to inspect its median");
  data.monitors.forEach((m) =>
    m.series.forEach(([ts, v]) => {
      if (v == null || ts < data.start) return;
      const d = new Date(ts * 1000);
      grid[(d.getDay() + 6) % 7][d.getHours()].push(v);
    }),
  );
  const names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const maximum = Math.max(
    1,
    ...grid.flatMap((row) => row.map((a) => quantile(a, 0.5) || 0)),
  );
  return (
    <div className="heat">
      <span />
      {Array.from({ length: 24 }, (_, i) => (
        <span key={i}>{i % 6 === 0 ? i : ""}</span>
      ))}
      {grid.map((row, i) => (
        <div className="heatrow" key={i}>
          <span>{names[i]}</span>
          {row.map((v, j) => {
            const val = quantile(v, 0.5),
              label =
                names[i] +
                " " +
                j +
                ":00 · " +
                ms(val) +
                " · " +
                v.length +
                " samples";
            return (
              <button
                aria-label={label}
                key={j}
                title={label}
                style={{
                  background:
                    val == null
                      ? "#f0f1f5"
                      : "rgba(85,72,232," +
                        (0.12 + (0.88 * val) / maximum) +
                        ")",
                }}
                onClick={() => select(label)}
              />
            );
          })}
        </div>
      ))}
      <p>{detail}</p>
    </div>
  );
}

export function Vitals({ data }: { data: Overview }) {
  const [rows, set] = useState<Datum[]>([]);
  const [device, change] = useState("mobile");
  useEffect(() => {
    api("pages?hours=" + Math.round((data.now - data.start) / 3600)).then((r) =>
      set(
        r.routes.flatMap((x: Datum) =>
          x.metrics.map((m: Datum) => ({
            ...m,
            site: r.sites.find((s: Datum) => s.id === x.site)?.origin,
          })),
        ),
      ),
    );
  }, [data.start]);
  const list = rows
    .filter((v) => v.device === device && v.metric === "LCP")
    .sort((a, b) => b.p75 - a.p75);
  return (
    <>
      <div className="bar widgetbar">
        <span className="small">LCP · P75</span>
        <select
          aria-label="Device"
          value={device}
          onChange={(e) => change(e.target.value)}
        >
          <option value="mobile">Mobile</option>
          <option value="desktop">Desktop</option>
        </select>
      </div>
      {!list.length && <div className="empty">No visitor measurements</div>}
      {list.map((r, i) => (
        <div key={i} className="score" title={r.site}>
          <div className="between">
            <b>{r.path}</b>
            <span>
              {ms(r.p75)} · {r.count} samples
            </span>
          </div>
          <div>
            <i style={{ width: (100 * r.p75) / (list[0].p75 || 1) + "%" }} />
          </div>
        </div>
      ))}
    </>
  );
}
