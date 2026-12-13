import { useEffect, useState } from "react";
import { api, clock, Datum, Monitor, ms, Overview } from "./core";
import { MapView, Trend, Health, Plot } from "./charts";
import { Heatmap, Vitals } from "./extra";
import { Dialog } from "./forms";
import { Plus, GripHorizontal, X, Trash2, ArrowRight } from "lucide-react";
import GridLayout, { WidthProvider, Layout } from "react-grid-layout";
import "react-grid-layout/css/styles.css";
import "react-resizable/css/styles.css";

type Action = (f: () => Promise<any>) => Promise<void>;
type Tools = { data: Overview; demo: boolean; action: Action };
export function Pages({
  hours,
  demo,
  action,
  add,
}: {
  hours: number;
  demo: boolean;
  action: Action;
  add: (url: string) => void;
}) {
  const [pages, setPages] = useState<Datum>({ sites: [], routes: [] }),
    [site, setSite] = useState(0),
    [modal, set] = useState(""),
    [selected, select] = useState(0);
  const load = () => api("pages?hours=" + hours).then(setPages);
  useEffect(() => {
    load();
    const t = setInterval(load, 10000);
    return () => clearInterval(t);
  }, [hours]);
  const s = pages.sites.find((x: Datum) => x.id === site) || pages.sites[0];
  const routes: Datum[] = pages.routes.filter((r: Datum) => r.site === s?.id);
  const active = routes.find((r) => r.id === selected);
  const pending = routes.filter((r) => r.mode === "pending").length;
  const [filter, apply] = useState("all");
  const [term, search] = useState("");
  const visible = routes.filter(
    (r) => (filter === "all" || r.mode === filter) && r.path.includes(term),
  );
  const [limit, more] = useState(30);
  function change(path: string, body: Datum = {}) {
    action(async () => {
      await api(path, body);
      set("");
      await load();
    });
  }
  const mode = (r: Datum, value: string) =>
    change("route/" + r.id + "/" + value);
  return (
    <>
      <div className="bar">
        <select
          aria-label="Site"
          onChange={(e) => {
            setSite(+e.target.value);
            select(0);
          }}
          value={s?.id || 0}
        >
          {pages.sites.map((v: Datum) => (
            <option value={v.id} key={v.id}>
              {v.origin}
            </option>
          ))}
        </select>
        {!demo && (
          <>
            <button onClick={() => set("Site")}>Add site</button>
            {s && (
              <>
                <button onClick={() => set("Path")}>Add path</button>
                <button onClick={() => set("Script")}>Install script</button>
                {s.sitemap && (
                  <button onClick={() => change("sites/" + s.id + "/sync")}>
                    Sync sitemap
                  </button>
                )}
              </>
            )}
          </>
        )}
      </div>
      {s?.error && <p className="error">Sitemap · {s.error}</p>}
      {s && (
        <div className="bar">
          <input
            aria-label="Search paths"
            placeholder="Search paths"
            value={term}
            onChange={(e) => search(e.target.value)}
          />
          <select
            aria-label="Filter routes"
            value={filter}
            onChange={(e) => apply(e.target.value)}
          >
            {["all", "pending", "public", "private", "ignored"].map((x) => (
              <option key={x} value={x}>
                {x === "pending" ? x + " (" + pending + ")" : x}
              </option>
            ))}
          </select>
        </div>
      )}
      <div className="panel">
        <h2>Page groups & discovery</h2>
        <p>
          Only confirmed routes collect visitor metrics. Scheduled checks are
          added separately.
        </p>
        {visible.slice(0, limit).map((r) => (
          <div className="item" key={r.id}>
            <button className="link" onClick={() => select(r.id)}>
              {r.path} <ArrowRight size={14} />
            </button>
            <span className="small">{r.sources.join(" · ")}</span>
            <b className="chip">{r.mode}</b>
            {!demo && (
              <>
                <select
                  value={r.mode}
                  aria-label={"Visibility " + r.path}
                  onChange={(e) => mode(r, e.target.value)}
                >
                  {[
                    "pending",
                    "public",
                    ...(r.path.includes(":id") ? ["private"] : []),
                    "ignored",
                  ].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
                {!r.path.includes(":id") && (
                  <button onClick={() => add(s.origin + r.path)}>
                    Monitor
                  </button>
                )}
              </>
            )}
          </div>
        ))}
        {!visible.length && (
          <div className="empty">
            {s
              ? "No matching paths"
              : "Add your site to find pages and collect Core Web Vitals."}
          </div>
        )}
        {visible.length > limit && (
          <button onClick={() => more(limit + 30)}>Load more</button>
        )}
      </div>
      {active && (
        <Dialog close={() => select(0)} title={active.path}>
          <p>Real visitors · 75th percentile · last {hours} h</p>
          {active.metrics.length > 0 && (
            <VisitorHistory key={active.id} route={active} hours={hours} />
          )}
          {!active.metrics.length && (
            <div className="empty">No visitor measurements</div>
          )}
          {Array.from(new Set<string>(active.metrics.map((x: Datum) => x.path)))
            .sort((a, b) =>
              a === active.path ? -1 : b === active.path ? 1 : 0,
            )
            .map((path) => (
              <section className="metricGroup" key={path}>
                <b>{path}</b>
                {["mobile", "desktop"].map((d) => (
                  <div className="item" key={d}>
                    <span>{d}</span>
                    {["LCP", "INP", "CLS"].map((k) => {
                      const val = active.metrics.find(
                        (x: Datum) =>
                          x.path === path && x.device === d && x.metric === k,
                      );
                      return (
                        <span key={k}>
                          <small>{k}</small>
                          <strong>
                            {!val
                              ? "—"
                              : k === "CLS"
                                ? val.p75.toFixed(3)
                                : ms(val.p75)}
                          </strong>
                          <small>
                            {val ? val.count + " samples" : "No data"}
                          </small>
                        </span>
                      );
                    })}
                  </div>
                ))}
                {!demo && path !== active.path && (
                  <button
                    onClick={() => {
                      select(0);
                      add(s.origin + path);
                    }}
                  >
                    Monitor page
                  </button>
                )}
              </section>
            ))}
        </Dialog>
      )}
      {modal && (
        <Dialog
          close={() => set("")}
          title={
            modal === "Script"
              ? "Install visitor metrics"
              : "Add " + modal.toLowerCase()
          }
        >
          {modal === "Script" ? (
            <>
              <p>
                Copy this tag to your site. Supply a public route template for
                discovery. Leave it out on private pages.
              </p>
              <code>
                {'<script referrerpolicy="no-referrer" defer src="' +
                  location.origin +
                  '/rum.js" data-site="' +
                  s.token +
                  '" data-template="/products/:id"></script>'}
              </code>
            </>
          ) : (
            <form
              className="form"
              onSubmit={(e) => {
                e.preventDefault();
                change(
                  modal === "Site" ? "sites" : "sites/" + s.id + "/routes",
                  Object.fromEntries(new FormData(e.currentTarget)),
                );
              }}
            >
              {modal === "Site" ? (
                <>
                  <label>
                    Site origin
                    <input
                      required
                      name="origin"
                      type="url"
                      placeholder="https://store.example"
                    />
                  </label>
                  <label>
                    Sitemap URL (optional)
                    <input
                      type="url"
                      name="sitemap"
                      placeholder="https://store.example/sitemap.xml"
                    />
                  </label>
                </>
              ) : (
                <label>
                  Path or template
                  <input name="path" required placeholder="/products/:id" />
                </label>
              )}
              <button className="primary">Add for review</button>
            </form>
          )}
        </Dialog>
      )}
    </>
  );
}

export function Agents({ data, action, demo }: Tools) {
  const [visible, set] = useState(false),
    [key, show] = useState("");
  return (
    <>
      <div className="panel">
        <div className="between">
          <h2>Regional agents</h2>
          {!demo && (
            <button onClick={() => set(true)}>
              <Plus /> Connect agent
            </button>
          )}
        </div>
        <div className="map">
          <MapView data={data} />
        </div>
        <div className="item">
          <b>local</b>
          <span>Primary server</span>
          <span className="chip">Built in</span>
        </div>
        {data.agents.map((a) => (
          <div className="item" key={a.id}>
            <b>{a.name}</b>
            <span>
              {a.lat}°, {a.lng}°
            </span>
            <span>Last contact · {clock(a.seen, true)}</span>
            <b
              className={"chip " + (data.now - a.seen < 60 ? "up" : "unknown")}
            >
              {data.now - a.seen < 60 ? "Online" : "No signal"}
            </b>
            {!demo && (
              <button
                aria-label="Remove agent"
                onClick={() => {
                  if (confirm("Revoke this agent?"))
                    action(() => api("agents/" + a.id, undefined, "DELETE"));
                }}
              >
                <Trash2 />
              </button>
            )}
          </div>
        ))}
      </div>
      {visible && (
        <Dialog
          close={() => {
            set(false);
            show("");
          }}
          title="Connect agent"
        >
          {key ? (
            <>
              <p>
                Save this key now. Set FICUSPULSE_AGENT_KEY and
                FICUSPULSE_SERVER on the remote agent.
              </p>
              <code>{key}</code>
            </>
          ) : (
            <form
              className="form"
              onSubmit={(e) => {
                e.preventDefault();
                const o = Object.fromEntries(new FormData(e.currentTarget));
                action(async () => show((await api("agents", o)).key));
              }}
            >
              {["name", "lat", "lng"].map((k, i) => (
                <label key={k}>
                  {["Region name", "Latitude", "Longitude"][i]}
                  <input
                    name={k}
                    required
                    type={i ? "number" : "text"}
                    step="any"
                  />
                </label>
              ))}
              <button className="primary">Generate key</button>
            </form>
          )}
        </Dialog>
      )}
    </>
  );
}
export function Settings({ action, demo }: Tools) {
  const [connected, set] = useState<string[]>([]),
    [active, edit] = useState("");
  const fields: Record<string, string[]> = {
    telegram: ["token", "chat"],
    email: ["host", "port", "username", "password", "sender", "recipient"],
    webhook: ["url"],
  };
  const load = () => api("channels").then(set);
  useEffect(() => {
    load();
  }, []);
  function save(k: string, body: Datum) {
    action(async () => {
      await api("channels/" + k, body);
      edit("");
      await load();
    });
  }
  return (
    <div className="panel">
      <h2>Notification channels</h2>
      <p>
        Receive alerts once a problem is confirmed and when a monitor recovers.
      </p>
      <div className="item">
        <b>Notification center</b>
        <span className="chip up">Enabled</span>
      </div>
      {Object.keys(fields).map((k) => (
        <div key={k}>
          <div className="item">
            <b>
              {k === "email"
                ? "Email · SMTP with STARTTLS"
                : k === "telegram"
                  ? "Telegram"
                  : "Webhook"}
            </b>
            <span className="chip">
              {connected.includes(k) ? "Connected" : "Not configured"}
            </span>
            {!demo && (
              <>
                <button onClick={() => edit(active === k ? "" : k)}>
                  Configure
                </button>
                {connected.includes(k) && (
                  <button onClick={() => save(k, {})}>Disconnect</button>
                )}
              </>
            )}
          </div>
          {active === k && (
            <form
              className="form"
              onSubmit={(e) => {
                e.preventDefault();
                save(k, Object.fromEntries(new FormData(e.currentTarget)));
              }}
            >
              {fields[k].map((f) => (
                <label key={f}>
                  {f}
                  <input
                    autoComplete="off"
                    name={f}
                    type={
                      ["token", "password"].includes(f) ? "password" : "text"
                    }
                    defaultValue={f === "port" ? 587 : ""}
                    required={!["username", "password"].includes(f)}
                  />
                </label>
              ))}
              <button className="primary">Save channel</button>
            </form>
          )}
        </div>
      ))}
    </div>
  );
}

const Grid = WidthProvider(GridLayout);
export function Boards({
  data,
  action,
  demo,
  open,
  preview,
}: { preview: (list: Datum[]) => void; open: (m: Monitor) => void } & Tools) {
  const [id, pick] = useState(0),
    [draft, set] = useState<Datum | null>(null),
    [width, resize] = useState(window.innerWidth);
  useEffect(() => {
    const fn = () => resize(window.innerWidth);
    window.addEventListener("resize", fn);
    return () => window.removeEventListener("resize", fn);
  }, []);
  const initial = [
    { i: "trend", x: 0, y: 0, w: 8, h: 7, kind: "Response time" },
    { i: "health", x: 8, y: 0, w: 4, h: 7, kind: "Uptime" },
  ];
  const board = draft ||
    data.boards.find((b) => b.id === id) ||
    data.boards[0] || { name: "My dashboard", widgets: initial };
  const widgets: Datum[] = board.widgets;
  const small = width < 850;
  function commit() {
    action(async () => {
      if (demo) {
        const id = board.id || Date.now();
        preview([...data.boards.filter((b) => b.id !== id), { ...board, id }]);
        pick(id);
        set(null);
        return;
      }
      const resp = await api(
        board.id ? "boards/" + board.id : "boards",
        board,
        board.id ? "PUT" : "POST",
      );
      pick(board.id || resp.id);
      set(null);
    });
  }
  function layout(l: Layout[]) {
    if (draft && !small)
      set({
        ...draft,
        widgets: widgets.map((w) => ({ ...w, ...l.find((x) => x.i === w.i) })),
      });
  }
  return (
    <>
      <div className="bar">
        {draft ? (
          <>
            <input
              aria-label="Dashboard name"
              value={draft.name}
              onChange={(e) => set({ ...draft, name: e.target.value })}
            />
            <select
              aria-label="Add widget"
              value=""
              onChange={(e) =>
                set({
                  ...draft,
                  widgets: [
                    ...widgets,
                    {
                      i: String(Date.now()),
                      x: 0,
                      y: widgets.reduce((a, w) => Math.max(a, w.y + w.h), 0),
                      w: 6,
                      h: 7,
                      kind: e.target.value,
                    },
                  ],
                })
              }
            >
              <option disabled value="">
                + Add widget
              </option>
              {[
                "Response time",
                "Uptime",
                "Compare pages",
                "Heatmap",
                "Slowest pages",
                "Regions",
                "Incidents",
              ].map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
            <button className="primary" onClick={commit}>
              Save
            </button>
            {demo && (
              <span className="small">Preview only · resets on reload</span>
            )}
            <button onClick={() => set(null)}>Cancel</button>
          </>
        ) : (
          <>
            {data.boards.length ? (
              <select
                aria-label="Select dashboard"
                value={board.id}
                onChange={(e) => pick(+e.target.value)}
              >
                {data.boards.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
            ) : (
              <h2>{board.name}</h2>
            )}
            <button onClick={() => set(board)}>Edit layout</button>
            <button onClick={() => set({ name: "New dashboard", widgets: [] })}>
              <Plus /> New dashboard
            </button>
            {board.id && !demo && (
              <button
                aria-label="Delete dashboard"
                onClick={() => {
                  if (confirm("Delete this dashboard?"))
                    action(() =>
                      api("boards/" + board.id, undefined, "DELETE"),
                    );
                }}
              >
                <Trash2 />
              </button>
            )}
          </>
        )}
      </div>
      {draft && (
        <p>
          {small
            ? "Switch to a larger screen to move and resize widgets."
            : "Drag a title to move its widget. Resize from the bottom right corner."}
        </p>
      )}
      <Grid
        cols={12}
        rowHeight={42}
        margin={[16, 16]}
        containerPadding={[0, 0]}
        isDraggable={!!draft && !small}
        isResizable={!!draft && !small}
        draggableHandle=".grip"
        onDragStop={layout}
        onResizeStop={layout}
      >
        {widgets.map((w, i) => (
          <div
            className="panel widget"
            key={w.i}
            data-grid={{
              x: small ? 0 : w.x,
              y: small ? i * 7 : w.y,
              w: small ? 12 : w.w,
              h: small ? 7 : w.h,
              minW: 4,
              minH: 6,
            }}
          >
            <div className="between">
              <h2 className="grip">
                {draft && <GripHorizontal size={17} />} {w.kind}
              </h2>
              {draft && (
                <button
                  className="icon"
                  aria-label="Remove widget"
                  onClick={() =>
                    set({
                      ...draft,
                      widgets: widgets.filter((x) => x.i !== w.i),
                    })
                  }
                >
                  <X />
                </button>
              )}
            </div>
            {w.kind === "Heatmap" ? (
              <Heatmap data={data} />
            ) : w.kind === "Slowest pages" ? (
              <Vitals data={data} />
            ) : w.kind === "Regions" ? (
              <MapView data={data} />
            ) : w.kind === "Uptime" ? (
              <Health data={data} onOpen={open} />
            ) : w.kind === "Incidents" ? (
              <Events data={data} />
            ) : (
              <Trend data={data} compare={w.kind === "Compare pages"} />
            )}
          </div>
        ))}
      </Grid>
      {!widgets.length && (
        <div className="empty">Add a widget to start your dashboard</div>
      )}
    </>
  );
}

export function Events({ data }: { data: Overview }) {
  return (
    <>
      {!data.incidents.length && (
        <div className="empty">No incidents recorded</div>
      )}
      {data.incidents.map((i) => (
        <details key={i.id}>
          <summary>
            <span className={"chip " + (i.closed ? "up" : "down")}>
              {i.closed ? "Resolved" : "Open"}
            </span>{" "}
            <b>
              {data.monitors.find((m) => m.id === i.mid)?.name ||
                "Archived monitor"}
            </b>{" "}
            · {i.kind} · {clock(i.opened, true)}
          </summary>
          <p>{i.detail}</p>
          <p>
            {i.closed
              ? "Recovery confirmed " + clock(i.closed, true)
              : "Awaiting recovery"}
          </p>
        </details>
      ))}
    </>
  );
}

function VisitorHistory({ route, hours }: { route: Datum; hours: number }) {
  const [path, choose] = useState(route.path),
    [metric, select] = useState("LCP"),
    [samples, set] = useState<Datum[]>([]);
  const paths = [...new Set<string>(route.metrics.map((v: Datum) => v.path))];
  useEffect(() => {
    let alive = true;
    api(
      "routes/" +
        route.id +
        "/history?" +
        new URLSearchParams({ path, metric, hours: String(hours) }),
    ).then((values) => {
      if (alive) set(values);
    });
    return () => {
      alive = false;
    };
  }, [hours, route.id, path, metric]);
  const opt = {
    textStyle: { fontFamily: "Inter Variable, sans-serif" },
    grid: { left: 55, right: 14, top: 15, bottom: 32 },
    tooltip: { trigger: "axis", renderMode: "richText", confine: true },
    xAxis: {
      type: "category",
      boundaryGap: false,
      axisTick: { show: false },
      axisLine: { show: false },
      axisLabel: { hideOverlap: true, fontSize: 10 },
      data: samples.map((s) => clock(s.ts, hours > 24)),
    },
    yAxis: {
      type: "value",
      splitNumber: 3,
      axisLabel: {
        fontSize: 10,
        formatter: metric === "CLS" ? "{value}" : "{value} ms",
      },
      splitLine: { lineStyle: { color: "#e4e7ef", type: "dashed" } },
    },
    series: ["mobile", "desktop"].map((device, i) => ({
      type: "line",
      name: device,
      data: samples.map((x) => x[device]),
      smooth: 0.15,
      showSymbol: true,
      symbolSize: 4,
      color: i ? "#15ad98" : "#554be8",
    })),
  };
  return (
    <>
      <div className="bar">
        <select
          aria-label="Visitor route"
          value={path}
          onChange={(e) => choose(e.target.value)}
        >
          {paths.map((p) => (
            <option key={p}>{p}</option>
          ))}
        </select>
        <select
          aria-label="Metric"
          value={metric}
          onChange={(e) => select(e.target.value)}
        >
          {["LCP", "INP", "CLS"].map((k) => (
            <option key={k}>{k}</option>
          ))}
        </select>
      </div>
      <div className="legend">
        <span>
          <i style={{ display: "inline-block", background: "#554be8" }} />{" "}
          Mobile
        </span>
        <span>
          <i style={{ display: "inline-block", background: "#15ad98" }} />{" "}
          Desktop
        </span>
      </div>
      {samples.some((x) => x.mobile != null || x.desktop != null) ? (
        <Plot label={metric + " by device"} option={opt} />
      ) : (
        <p>No samples during this period.</p>
      )}
    </>
  );
}
