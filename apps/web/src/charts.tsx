import { useEffect, useRef, useState } from "react";
import * as echarts from "echarts/core";
import { LineChart, MapChart, ScatterChart } from "echarts/charts";
import {
  TooltipComponent,
  GridComponent,
  GeoComponent,
  MarkLineComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import {
  bucket,
  clock,
  Datum,
  Monitor,
  ms,
  Overview,
  palette,
  pct,
  quantile,
} from "./core";
echarts.use([
  LineChart,
  ScatterChart,
  MapChart,
  TooltipComponent,
  GeoComponent,
  GridComponent,
  CanvasRenderer,
  MarkLineComponent,
]);
export function Plot({ option, label }: { option: Datum; label: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);
  useEffect(() => {
    const el = ref.current!,
      view = echarts.init(el);
    chart.current = view;
    const obs = new ResizeObserver(() => view.resize());
    obs.observe(el);
    return () => {
      obs.disconnect();
      view.dispose();
    };
  }, []);
  useEffect(() => {
    chart.current?.setOption(option, { notMerge: true });
  }, [option]);
  return <div ref={ref} className="plot" role="img" aria-label={label} />;
}
export function Trend({
  data,
  compare = false,
}: {
  data: Overview;
  compare?: boolean;
}) {
  const { monitors: items, now: end } = data;
  const start = Math.max(
    data.start,
    Math.min(end - 1, ...items.map((m) => m.created)),
  );
  const [hidden, setHidden] = useState<string[]>([]);
  const count = Math.min(
    140,
    Math.max(...items.map((m) => m.series.length), 1),
  );
  const all = items.flatMap((m) => m.series);
  const b = bucket(all, start, end, count);
  const series = compare
    ? items.map((m, i) => ({
        name: m.name,
        color: palette[i % 6],
        values: bucket(m.series, start, end, count).map((x) =>
          quantile(x.values, 0.5),
        ),
      }))
    : [
        {
          name: "Median",
          color: palette[0],
          values: b.map((x) => quantile(x.values, 0.5)),
        },
        {
          name: "P95",
          color: "#16ac97",
          values: b.map((x) => quantile(x.values, 0.95)),
        },
      ];
  const lines = series.filter((s) => !hidden.includes(s.name));
  const options = {
    animationDuration: 400,
    textStyle: { fontFamily: "Inter Variable, sans-serif" },
    grid: { top: 16, bottom: 29, left: 58, right: 15 },
    tooltip: {
      trigger: "axis",
      renderMode: "richText",
      confine: true,
      backgroundColor: "#1a2338",
      textStyle: { color: "#ffffff", fontSize: 12 },
      borderWidth: 0,
      valueFormatter: ms,
    },
    xAxis: {
      type: "category",
      boundaryGap: false,
      axisTick: { show: false },
      axisLine: { show: false },
      data: b.map((x) =>
        end - start <= 600
          ? new Date(x.ts * 1000).toLocaleTimeString("en-GB")
          : clock(x.ts, end - start > 86400),
      ),
      axisLabel: {
        color: "#80899d",
        fontSize: 11,
        margin: 15,
        hideOverlap: true,
        interval: Math.max(
          0,
          Math.floor(count / (end - start > 86400 ? 5 : 7)) - 1,
        ),
      },
    },
    yAxis: {
      type: "value",
      min: 0,
      splitNumber: 4,
      axisLabel: {
        color: "#80899d",
        fontSize: 11,
        margin: 10,
        formatter: "{value} ms",
      },
      splitLine: { lineStyle: { color: "#e7eaf1", type: "dashed" } },
    },
    series: lines.map(({ name, color, values }) => ({
      type: "line",
      name,
      data: values,
      smooth: 0.22,
      showSymbol: values.filter((x) => x != null).length < 10,
      symbol: "circle",
      symbolSize: 6,
      itemStyle: { color },
      lineStyle: { width: 2.2, color },
      areaStyle: {
        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: color + "38" },
          { offset: 1, color: color + "03" },
        ]),
      },
    })),
  };
  return (
    <div className="trend">
      <div className="legend">
        {series.map((l) => (
          <button
            type="button"
            className={hidden.includes(l.name) ? "muted" : ""}
            key={l.name}
            onClick={() =>
              setHidden(
                hidden.includes(l.name)
                  ? hidden.filter((x) => x !== l.name)
                  : [...hidden, l.name],
              )
            }
          >
            <i style={{ background: l.color }} />
            {l.name}
          </button>
        ))}
      </div>
      {all.some((x) => x[1] != null) ? (
        <Plot
          label="Response time distribution by interval, milliseconds"
          option={options}
        />
      ) : (
        <div className="empty">Waiting for successful checks</div>
      )}
    </div>
  );
}
export function Spark({
  values,
  color,
  uid,
}: {
  values: (number | null)[];
  color: string;
  uid: string;
}) {
  const samples = values.filter((x): x is number => x != null);
  if (!samples.length) return null;
  const min = Math.min(...samples),
    max = Math.max(...samples);
  const y = (n: number) =>
    max === min ? 18 : 32 - (28 * (n - min)) / (max - min);
  let line = "",
    area = "";
  values.forEach((v, i) => {
    if (v === null) return;
    const x = (100 * i) / (values.length - 1 || 1);
    const first = i === 0 || values[i - 1] === null,
      last = i === values.length - 1 || values[i + 1] === null;
    line += (first ? "M" : "L") + x + " " + y(v);
    area +=
      (first ? "M" + x + " 39" : "") +
      "L" +
      x +
      " " +
      y(v) +
      (last ? "L" + x + " 39Z" : "");
  });
  return (
    <svg
      viewBox="0 0 100 40"
      className="spark"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={uid} x1="0" x2="0" y1="0" y2="1">
          <stop stopColor={color} stopOpacity=".23" />
          <stop offset="1" stopColor={color} stopOpacity=".01" />
        </linearGradient>
      </defs>
      <path d={area} fill={"url(#" + uid + ")"} />
      <path
        d={line}
        fill="none"
        stroke={color}
        strokeLinejoin="round"
        strokeWidth="1.7"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}
export function Health({
  data,
  onOpen,
}: {
  data: Overview;
  onOpen: (m: Monitor) => void;
}) {
  return (
    <div className="health">
      {data.monitors.slice(0, 6).map((m) => (
        <button key={m.id} onClick={() => onOpen(m)}>
          <div className="between">
            <span>{m.name}</span>
            <b>{pct(m.uptime)}</b>
          </div>
          <div className="strip">
            {bucket(m.series, data.start, data.now, 48).map((b, i) => (
              <i
                key={i}
                title={
                  clock(b.ts, true) +
                  " · " +
                  (b.bad
                    ? "Outage"
                    : b.unknown || !b.good
                      ? "Missing data"
                      : "Up")
                }
                className={b.bad ? "bad" : b.unknown || !b.good ? "gap" : ""}
              />
            ))}
          </div>
        </button>
      ))}
      {!data.monitors.length && <div className="empty">No monitors yet</div>}
    </div>
  );
}
export function MapView({ data }: { data: Overview }) {
  const [ready, set] = useState(false);
  useEffect(() => {
    Promise.all([
      import("world-atlas/countries-110m.json"),
      import("topojson-client"),
    ]).then(([topo, lib]) => {
      const world = topo.default as any;
      echarts.registerMap(
        "world",
        lib.feature(world, world.objects.countries) as any,
      );
      set(true);
    });
  }, []);
  if (!ready) return <div className="empty">Loading map…</div>;
  return (
    <Plot
      label="Regional agents"
      option={{
        geo: {
          map: "world",
          silent: true,
          top: 8,
          bottom: -36,
          left: 0,
          right: 0,
          itemStyle: { areaColor: "#e1e6f4", borderColor: "#fff" },
        },
        tooltip: { renderMode: "richText", formatter: (p: any) => p.name },
        series: [
          {
            type: "scatter",
            coordinateSystem: "geo",
            symbolSize: 14,
            data: data.agents.map((a) => ({
              name: a.name,
              value: [a.lng, a.lat],
              itemStyle: {
                color: data.now - a.seen < 60 ? "#574ee7" : "#98a2b3",
                borderColor: "#fff",
                borderWidth: 2,
              },
            })),
          },
        ],
      }}
    />
  );
}
