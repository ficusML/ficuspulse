import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  Radio,
  Globe2,
  TriangleAlert,
  PanelsTopLeft,
  Settings2,
  Bell,
  Plus,
  ChevronRight,
  Activity,
  ArrowUpRight,
  LogOut,
  Menu,
  Search,
  Timer,
  CalendarDays,
  ArrowLeft,
  Pause,
  Play,
  SquarePen,
  Trash2,
  ChartNoAxesCombined,
  Server,
  Layers3,
} from "lucide-react";
import {
  api,
  bucket,
  clock,
  Datum,
  Monitor,
  ms,
  Overview,
  pct,
  quantile,
  statusLabel,
  palette,
} from "./core";
import { Spark, Trend, Health } from "./charts";
import { Dialog, Login, MonitorForm } from "./forms";
import { Agents, Boards, Events, Pages, Settings } from "./features";
import "@fontsource-variable/inter";
import "./style.css";

const navigation = [
  ["Overview", LayoutDashboard],
  ["Monitors", Radio],
  ["Pages", Layers3],
  ["Incidents", TriangleAlert],
  ["Agents", Globe2],
  ["Dashboards", PanelsTopLeft],
  ["Notifications", Bell],
  ["Settings", Settings2],
] as const;
const ranges = [
  ["1", "Last hour"],
  ["24", "Last 24 hours"],
  ["168", "Last 7 days"],
  ["720", "Last 30 days"],
];
function Cards({ data }: { data: Overview }) {
  const { monitors: list, now: end, start } = data;
  const rows = list.flatMap((m) => m.series);
  const b = bucket(rows, start, end, 36);
  const use = list.filter((x) => x.active);
  const known = b.reduce((s, x) => s + x.good + x.bad, 0),
    total = list.reduce(
      (s, m) => s + Math.max(0, end - Math.max(start, m.created)),
      0,
    );
  const up = known ? (100 * b.reduce((s, x) => s + x.good, 0)) / known : null;
  const median = quantile(
    rows.flatMap((r) => (r[1] == null ? [] : [r[1]])),
    0.5,
  );
  const incidents = data.incidents.filter(
    (x) => x.opened >= start && list.some((m) => m.id === x.mid),
  );
  const opened = data.incidents.filter(
    (x) => !x.closed && list.some((m) => m.id === x.mid),
  );
  const cards = [
    {
      name: "Uptime",
      icon: Activity,
      val: pct(up),
      color: "#0aab80",
      info:
        use.filter((x) => x.state === "up").length +
        " of " +
        use.length +
        " monitors up",
      v: b.map((x) => (x.good + x.bad ? x.good / (x.good + x.bad) : null)),
    },
    {
      name: "Response time",
      icon: Timer,
      val: ms(median),
      color: "#594cee",
      info:
        "Median · " +
        rows.filter((r) => r[1] != null).length.toLocaleString("en-US") +
        " checks",
      v: b.map((x) => quantile(x.values, 0.5)),
    },
    {
      name: "Coverage",
      icon: ChartNoAxesCombined,
      val: pct(total ? Math.min(100, (100 * known) / total) : null),
      color: "#2987e7",
      info: "Observed time",
      v: b.map((x) => x.good + x.bad),
    },
    {
      name: "Incidents",
      icon: TriangleAlert,
      val: incidents.length,
      color: "#eb8235",
      info: opened.length
        ? opened.length + " still open"
        : "No active incidents",
      v: b.map(
        (x, i) =>
          incidents.filter(
            (y) => y.opened >= x.ts && y.opened < (b[i + 1]?.ts || end),
          ).length,
      ),
    },
  ];
  return (
    <div className="cards">
      {cards.map(({ icon: Icon, name, val, info, color, v }, i) => (
        <article className="panel stat" key={name}>
          <div className="statTitle">
            <span style={{ color, backgroundColor: color + "12" }}>
              <Icon size={17} />
            </span>
            {name}
          </div>
          <div className="big">{val}</div>
          <div className="small">{info}</div>
          <Spark color={color} values={v} uid={"s" + i} />
        </article>
      ))}
    </div>
  );
}

function MonitorList({
  data,
  open,
  all,
  more,
}: {
  data: Overview;
  open: (m: Monitor) => void;
  all: boolean;
  more: () => void;
}) {
  const [term, set] = useState(""),
    [status, filter] = useState("");
  const list = data.monitors.filter(
    (m) =>
      (m.name + " " + m.url).toLowerCase().includes(term.toLowerCase()) &&
      (!status || m.state === status),
  );
  return (
    <section className="panel tableBox">
      <div className="between tableHead">
        <h2>
          Monitors <em>{data.monitors.length}</em>
        </h2>
        {all ? (
          <div className="bar">
            <label className="search">
              <Search size={16} />
              <input
                placeholder="Search monitors"
                value={term}
                onChange={(e) => set(e.target.value)}
              />
            </label>
            <select
              value={status}
              aria-label="Status"
              onChange={(e) => filter(e.target.value)}
            >
              <option value="">All statuses</option>
              {Object.entries(statusLabel).map(([v, n]) => (
                <option key={v} value={v}>
                  {n}
                </option>
              ))}
            </select>
          </div>
        ) : (
          <button className="link" onClick={more}>
            View all <ArrowUpRight />
          </button>
        )}
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              {[
                "Monitor",
                "Status",
                "Uptime",
                "Median",
                "P95",
                "Response time",
                "Last check",
                "",
              ].map((x) => (
                <th key={x}>{x}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {list.slice(0, all ? undefined : 5).map((m, i) => (
              <tr key={m.id} onClick={() => open(m)}>
                <td>
                  <button className="rowName">
                    <span className="siteIcon">
                      {m.settings.selector ? (
                        <PanelsTopLeft />
                      ) : m.url.includes("/api/") ? (
                        <Server />
                      ) : (
                        <Globe2 />
                      )}
                    </span>
                    <span>
                      {m.name}
                      <small>{m.url.replace(/^https?:\/\//, "")}</small>
                    </span>
                  </button>
                </td>
                <td>
                  <span className={"chip " + m.state}>
                    <i />
                    {statusLabel[m.state]}
                  </span>
                </td>
                <td>{pct(m.uptime)}</td>
                <td>{ms(m.p50)}</td>
                <td>{ms(m.p95)}</td>
                <td>
                  <Spark
                    uid={"m" + i}
                    color={palette[0]}
                    values={bucket(m.series, data.start, data.now, 42).map(
                      (b) => quantile(b.values, 0.5),
                    )}
                  />
                </td>
                <td className="secondary">{clock(m.last)}</td>
                <td>
                  <ChevronRight size={16} color="#9aa3b6" />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!list.length && <div className="empty">No matching monitors</div>}
    </section>
  );
}

function Details({
  m,
  data,
  edit,
  action,
  demo,
  back,
}: {
  m: Monitor;
  data: Overview;
  edit: () => void;
  action: (f: () => Promise<any>) => Promise<void>;
  demo: boolean;
  back: () => void;
}) {
  const [samples, load] = useState<Datum[]>([]);
  useEffect(() => {
    api("monitors/" + m.id + "/samples").then(load);
  }, [m.id, m.last]);
  const filtered = { ...data, monitors: [m] };
  return (
    <>
      <div className="between">
        <div>
          <h2>
            {m.name}{" "}
            <span className={"chip " + m.state}>{statusLabel[m.state]}</span>
          </h2>
          <p>
            {m.url} · {m.settings.selector ? "Browser" : "HTTP"} · every{" "}
            {m.settings.interval}s
          </p>
        </div>
        {!demo && (
          <div className="bar">
            <button onClick={edit}>
              <SquarePen /> Edit
            </button>
            <button
              onClick={() =>
                action(() =>
                  api(
                    "monitors/" + m.id + "/" + (m.active ? "pause" : "resume"),
                    {},
                  ),
                )
              }
            >
              {m.active ? <Pause /> : <Play />}
              {m.active ? "Pause" : "Resume"}
            </button>
            <button
              aria-label="Archive"
              onClick={() => {
                if (confirm("Archive this monitor?"))
                  action(async () => {
                    await api("monitors/" + m.id + "/archive", {});
                    back();
                  });
              }}
            >
              <Trash2 />
            </button>
          </div>
        )}
      </div>
      <Cards data={filtered} />
      <section className="panel">
        <div className="between">
          <h2>Response time</h2>
          <span className="small">P99 · {ms(m.p99)}</span>
        </div>
        <div className="mainChart">
          <Trend data={filtered} />
        </div>
        <Health
          data={filtered}
          onOpen={() => document.querySelector(".tableBox")?.scrollIntoView()}
        />
      </section>
      <section className="panel tableBox">
        <div className="tableHead">
          <h2>Recent checks · all regions</h2>
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Time",
                  "Location",
                  "Result",
                  "DNS",
                  "TCP",
                  "TLS",
                  "Headers",
                  "Total",
                  "TLS expiry",
                ].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {samples.map((row, i) => {
                const v = row.result || {};
                return (
                  <tr key={i}>
                    <td>{clock(row.ts, true)}</td>
                    <td>{row.region}</td>
                    <td>
                      {v.code || v.reason || v.error || "—"}{" "}
                      {row.anomaly ? " · Anomaly" : ""}
                    </td>
                    {["dns", "tcp", "tls", "headers_ms", "ms"].map((k) => (
                      <td key={k}>{ms(v[k])}</td>
                    ))}
                    <td>{clock(v.tls_expiry, true)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

function Workspace({ demo, reset }: { demo: boolean; reset: () => void }) {
  const [view, setView] = useState("Overview"),
    [data, update] = useState<Overview>(),
    [hours, range] = useState(24),
    [region, location] = useState(""),
    [id, pick] = useState(0),
    [drawer, expand] = useState(false),
    [modal, show] = useState<Datum | null>(null),
    [error, message] = useState(""),
    [revision, refresh] = useState(0);
  const [demoBoards, setDemoBoards] = useState<Datum[]>([]);
  function go(name: string) {
    setView(name);
    pick(0);
    expand(false);
    message("");
    window.scrollTo(0, 0);
  }
  function open(m: Monitor) {
    go("Monitors");
    pick(m.id);
  }
  function add(url?: string) {
    if (demo) {
      message("This demo is read-only. Add monitors in your own installation.");
      return;
    }
    show({ url });
  }
  useEffect(() => {
    let alive = true;
    const load = () =>
      api("overview?hours=" + hours + "&region=" + encodeURIComponent(region))
        .then((d) => {
          if (alive) update(d);
        })
        .catch((e) => {
          if (alive) {
            if (e.message === "Sign in to continue") reset();
            else message(e.message);
          }
        });
    load();
    const timer = setInterval(load, 15000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [hours, region, revision]);
  async function action(fn: () => Promise<any>) {
    try {
      await fn();
      refresh((n) => n + 1);
    } catch (e: any) {
      message(e.message);
    }
  }
  if (!data)
    return <div className="empty">{error || "Loading your workspace…"}</div>;
  const tools = { data, demo, action };
  const chosen = data.monitors.find((m) => m.id === id);
  const count = data.incidents.filter((x) => !x.closed).length;
  const live = data.monitors.filter((m) => m.active);
  const allUp = live.length && live.every((m) => m.state === "up");
  return (
    <div className={"app " + (drawer ? "expanded" : "")}>
      {drawer && <div className="backdrop" onClick={() => expand(false)} />}
      <aside>
        <div className="brand">
          <img src="/mark.svg" />
          FicusPulse
        </div>
        <nav>
          {navigation.map(([name, Icon], i) => (
            <React.Fragment key={name}>
              {i === 0 && <h4>Workspace</h4>}
              {i === 5 && <h4>Manage</h4>}
              <button
                className={view === name ? "active" : ""}
                onClick={() => go(name)}
              >
                <Icon />
                {name}
                {name === "Incidents" && count > 0 && <em>{count}</em>}
              </button>
            </React.Fragment>
          ))}
        </nav>
        <div className="sideEnd">
          <div className="version">
            <span className="dot" /> {demo ? "Demo workspace" : "Self-hosted"}{" "}
            <span>v0.1.0</span>
          </div>
          <div className="person">
            <div className="avatar">{demo ? "FM" : "A"}</div>
            <div>
              <b>{demo ? "ficusML" : "Administrator"}</b>
              <small>{demo ? "Demo data" : "Workspace owner"}</small>
            </div>
            {!demo && (
              <button
                className="icon"
                aria-label="Sign out"
                onClick={() =>
                  action(async () => {
                    await api("session", undefined, "DELETE");
                    reset();
                  })
                }
              >
                <LogOut />
              </button>
            )}
          </div>
        </div>
      </aside>
      <div className="body">
        <header>
          <div className="crumb">
            <button
              className="icon hamburger"
              onClick={() => expand(true)}
              aria-label="Menu"
            >
              <Menu />
            </button>
            <span>Workspace</span>
            <ChevronRight size={14} />
            <b>{view}</b>
          </div>
          <div className="bar">
            {demo && <span className="demo">Demo data</span>}
            <button
              className="icon"
              aria-label="Notifications"
              onClick={() => go("Notifications")}
            >
              <Bell />
            </button>
          </div>
        </header>
        <main>
          {error && (
            <button className="error" onClick={() => message("")}>
              {error} ×
            </button>
          )}
          <div className="title">
            <div>
              <h1>
                {chosen ? (
                  <button className="link" onClick={() => go("Monitors")}>
                    <ArrowLeft /> All monitors
                  </button>
                ) : (
                  view
                )}
              </h1>
              {view === "Overview" && (
                <div className="sub">
                  {!!live.length && (
                    <span className={"dot " + (allUp ? "" : "warn")} />
                  )}
                  {allUp
                    ? "All monitors operational"
                    : live.length
                      ? "Review current monitor status"
                      : "Your monitoring workspace"}
                  <span className="divider">·</span>
                  {demo ? "Sample snapshot" : "Updated " + clock(data.now)}
                </div>
              )}
            </div>
            {["Overview", "Monitors", "Pages", "Dashboards"].includes(view) && (
              <div className="bar">
                {!!data.agents.length && view !== "Pages" && (
                  <label className="pick">
                    <Globe2 />
                    <select
                      aria-label="Region"
                      value={region}
                      onChange={(e) => location(e.target.value)}
                    >
                      <option value="">All regions</option>
                      {["local", ...data.agents.map((a) => a.name)].map((a) => (
                        <option key={a}>{a}</option>
                      ))}
                    </select>
                  </label>
                )}
                <label className="pick">
                  <CalendarDays />
                  <select
                    aria-label="Period"
                    value={hours}
                    onChange={(e) => range(+e.target.value)}
                  >
                    {ranges.map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </select>
                </label>
                {!demo &&
                  !chosen &&
                  ["Overview", "Monitors"].includes(view) && (
                    <button className="primary" onClick={() => add()}>
                      <Plus />
                      Add monitor
                    </button>
                  )}
                {demo && view === "Overview" && (
                  <button className="primary" onClick={() => go("Dashboards")}>
                    <PanelsTopLeft />
                    Customize
                  </button>
                )}
              </div>
            )}
          </div>
          {chosen ? (
            <Details
              m={chosen}
              {...tools}
              edit={() => show({ m: chosen })}
              back={() => go("Monitors")}
            />
          ) : (
            <>
              {["Overview", "Monitors"].includes(view) &&
                !data.monitors.length && (
                  <section className="panel empty welcome">
                    <Activity size={40} />
                    <h2>Monitor your first page</h2>
                    <p>
                      Confirm a URL to start tracking response times, uptime and
                      incidents.
                    </p>
                    <button className="primary" onClick={() => add()}>
                      <Plus />
                      Add monitor
                    </button>
                  </section>
                )}
              {view === "Overview" && !!data.monitors.length && (
                <>
                  <Cards data={data} />
                  <div className="analytics">
                    <section className="panel">
                      <div className="between">
                        <h2>Response time</h2>
                        <span className="small">Milliseconds</span>
                      </div>
                      <div className="mainChart">
                        <Trend data={data} />
                      </div>
                    </section>
                    <section className="panel">
                      <div className="between">
                        <h2>Uptime history</h2>
                        <span className="small">{hours}h</span>
                      </div>
                      <Health data={data} onOpen={open} />
                    </section>
                  </div>
                </>
              )}
              {["Overview", "Monitors"].includes(view) &&
                !!data.monitors.length && (
                  <MonitorList
                    all={view === "Monitors"}
                    data={data}
                    open={open}
                    more={() => go("Monitors")}
                  />
                )}
              {view === "Pages" && (
                <Pages demo={demo} action={action} hours={hours} add={add} />
              )}
              {view === "Agents" && <Agents {...tools} />}
              {view === "Settings" && <Settings {...tools} />}
              {view === "Dashboards" && (
                <Boards
                  {...tools}
                  data={{ ...data, boards: demo ? demoBoards : data.boards }}
                  open={open}
                  preview={setDemoBoards}
                />
              )}
              {view === "Incidents" && (
                <section className="panel">
                  <h2>Incident history</h2>
                  <Events data={data} />
                </section>
              )}
              {view === "Notifications" && (
                <section className="panel">
                  <h2>Delivery history</h2>
                  {!data.notifications.length && (
                    <div className="empty">No notifications yet</div>
                  )}
                  {data.notifications.map((n) => (
                    <div key={n.id} className="item">
                      <b>{n.body.monitor}</b>
                      <span>
                        {n.body.type} · {n.body.event}
                      </span>
                      <span>
                        {n.channel} · {n.status}
                      </span>
                      <span className="small">{clock(n.body.time, true)}</span>
                      {n.status === "failed" && !demo && (
                        <button
                          onClick={() =>
                            action(() => api("delivery/" + n.id + "/retry", {}))
                          }
                        >
                          Retry
                        </button>
                      )}
                    </div>
                  ))}
                </section>
              )}
            </>
          )}
        </main>
      </div>
      {modal && (
        <Dialog
          title={modal.m ? "Edit monitor" : "Add monitor"}
          close={() => show(null)}
        >
          <MonitorForm
            m={modal.m}
            url={modal.url}
            data={data}
            done={() => {
              show(null);
              refresh((n) => n + 1);
            }}
          />
        </Dialog>
      )}
    </div>
  );
}
function App() {
  const [session, set] = useState<Datum>();
  const load = () =>
    api("session")
      .then(set)
      .catch((e) => set({ error: e.message }));
  useEffect(() => {
    load();
  }, []);
  if (!session || session.error)
    return (
      <div className="empty">{session?.error || "Loading FicusPulse…"}</div>
    );
  return session.authenticated ? (
    <Workspace demo={session.demo} reset={load} />
  ) : (
    <Login setup={session.setup} done={load} />
  );
}
createRoot(document.getElementById("root")!).render(<App />);
