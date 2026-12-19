import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  X,
  LayoutDashboard,
  ChartNoAxesCombined,
  Workflow,
  ShieldCheck,
  TriangleAlert,
  Settings2,
  Sparkles,
  Activity,
  BusFront,
  UsersRound,
  Clock3,
  Timer,
  Pause,
  Play,
  ArrowRight,
  ChevronRight,
  Send,
  Check,
  Menu,
  Radio,
  Layers3,
  Database,
  HardDrive,
  ChevronsUpDown,
  MapPin,
} from "lucide-react";
import "@fontsource-variable/inter";
import "@fontsource-variable/manrope";
import "./style.css";
import { Data, Incident, Report, colors, timestamp, clock, fmt } from "./types";
import { Architecture, Evidence } from "./Inspection";
import { Network } from "./Network";
const pages = {
  Overview: LayoutDashboard,
  Incidents: TriangleAlert,
  Pipelines: Workflow,
  "Data quality": ShieldCheck,
  Analytics: ChartNoAxesCombined,
  Assistant: Sparkles,
  Evaluation: Activity,
  Settings: Settings2,
};
type Page = keyof typeof pages;
const pageNames = Object.keys(pages) as Page[];
const labels = [
  "Network overview",
  "Incident centre",
  "Pipeline health",
  "Data quality",
  "Historical analytics",
  "Investigation assistant",
  "Performance & evaluation",
  "Simulation settings",
];
const profiles: Record<string, string> = {
  mixed: "Rotating incidents",
  normal: "Standard service",
  delay: "Bus delay",
  schema: "Missing GPS",
  lag: "Telemetry lag",
  duplicates: "Publisher retries",
  crowding: "Metro crowding",
};
const api = async (path: string, body?: object) => {
  const r = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Transit": "console",
          },
          body: JSON.stringify(body),
        }
      : {},
  );
  if (!r.ok) {
    const msg = (await r.json()).detail;
    throw new Error(
      typeof msg === "string" ? msg : "Check the request and try again.",
    );
  }
  return r.json();
};
const severity = (i: Incident) =>
  i.severity === "High"
    ? "var(--red)"
    : i.severity === "Medium"
      ? "var(--gold)"
      : "var(--mint)";
function Line({
  values,
  color,
  mini = false,
  labels = [],
  unit = "",
}: {
  values: number[];
  color: string;
  mini?: boolean;
  labels?: string[];
  unit?: string;
}) {
  const id = React.useId().replaceAll(":", "");
  const [index, hover] = useState(-1);
  const low = Math.min(...values),
    high = Math.max(...values),
    range = high - low || 1;
  const x = (i: number) => (i * 500) / Math.max(1, values.length - 1);
  const y = (v: number) => (high === low ? 51 : 92 - ((v - low) / range) * 83);
  const pts = values.map((v, i) => x(i) + "," + y(v)).join(" ");
  return (
    <div
      className={mini ? "spark" : "plot"}
      role={mini ? undefined : "slider"}
      aria-label={mini ? undefined : "Inspect data point"}
      tabIndex={mini ? undefined : 0}
      aria-valuemin={mini ? undefined : 1}
      aria-valuemax={mini ? undefined : values.length}
      aria-valuenow={mini ? undefined : index < 0 ? values.length : index + 1}
      aria-valuetext={
        mini ? undefined : labels.at(index) + " " + values.at(index) + unit
      }
      onFocus={() => hover(values.length - 1)}
      onBlur={() => hover(-1)}
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
          e.preventDefault();
          hover(
            Math.min(
              values.length - 1,
              Math.max(
                0,
                (index < 0 ? values.length - 1 : index) +
                  (e.key === "ArrowLeft" ? -1 : 1),
              ),
            ),
          );
        }
      }}
    >
      {!mini && (
        <div className="axis">
          {[high, low + range / 2, low].map((v, i) => (
            <small key={i}>
              {fmt(high === low ? low : v)}
              {unit}
            </small>
          ))}
        </div>
      )}
      <svg
        viewBox="0 0 500 110"
        preserveAspectRatio="none"
        onPointerLeave={() => hover(-1)}
        onPointerMove={(e) => {
          const b = e.currentTarget.getBoundingClientRect();
          hover(
            Math.round(((e.clientX - b.left) / b.width) * (values.length - 1)),
          );
        }}
      >
        <defs>
          <linearGradient id={id} x1="0" x2="0" y1="0" y2="1">
            <stop stopColor={color} stopOpacity=".24" />
            <stop offset="1" stopColor={color} stopOpacity="0" />
          </linearGradient>
        </defs>
        {!mini &&
          [9, 50, 92].map((v) => (
            <path
              key={v}
              d={"M0 " + v + "h500"}
              stroke="#345055"
              strokeDasharray="3 4"
            />
          ))}
        <polygon
          points={"0,110 " + pts + " 500,110"}
          fill={"url(#" + id + ")"}
        />
        <polyline
          points={pts}
          stroke={color}
          strokeWidth={mini ? 1.6 : 2.3}
          strokeLinejoin="round"
          strokeLinecap="round"
          vectorEffect="non-scaling-stroke"
          fill="none"
        />
        {!mini && index >= 0 && (
          <path stroke={color} d={"M" + x(index) + " 0v110"} />
        )}
      </svg>
      {!mini && (
        <>
          <div className="times">
            {[0, 0.25, 0.5, 0.75, 1].map((p) => (
              <small key={p}>
                {labels[Math.round((values.length - 1) * p)]}
              </small>
            ))}
          </div>
          {index >= 0 && index < values.length && (
            <b
              className="tip"
              style={{ left: Math.min((index / values.length) * 80, 70) + "%" }}
            >
              {labels[index]} · {fmt(values[index])}
              {unit}
            </b>
          )}
        </>
      )}
    </div>
  );
}
function Stats({ d }: { d: Data }) {
  const m = d.series.at(-1)!;
  return (
    <div className="stats">
      {(
        [
          [
            "Active vehicles",
            BusFront,
            "vehicles",
            "",
            colors.metro,
            "Reporting now",
          ],
          [
            "Passengers aboard",
            UsersRound,
            "riders",
            "",
            colors.water,
            "Across all modes",
          ],
          [
            "On-time service",
            Clock3,
            "ontime",
            "%",
            colors.bus,
            "Within 3 min",
          ],
          [
            "Peak ingest lag",
            Timer,
            "max_lag_seconds",
            "s",
            "#f68f96",
            "120s threshold",
          ],
        ] as const
      ).map(([label, Icon, field, unit, color, info]) => (
        <section className="panel stat" key={label}>
          <div>
            <Icon size={18} style={{ color }} />
            {label}
          </div>
          <strong>
            {fmt(m[field])}
            <em>{unit}</em>
          </strong>
          <small>{info}</small>
          {field === "vehicles" ? (
            <div className="modes">
              {Object.values(colors).map((c, i) => (
                <span
                  key={c}
                  title={["Metro", "Water Metro", "Bus"][i]}
                  style={{ color: c }}
                >
                  {
                    d.vehicles.filter((v) => v.mode === Object.keys(colors)[i])
                      .length
                  }
                </span>
              ))}
            </div>
          ) : (
            <Line
              values={d.series.slice(-35).map((r) => r[field])}
              mini
              color={color}
            />
          )}
        </section>
      ))}
    </div>
  );
}
type Nav = (page: Page, i?: Incident) => void;
function Feed({
  d,
  nav,
  full = false,
  approve,
}: {
  d: Data;
  nav: Nav;
  full?: boolean;
  approve?: (id: number) => void;
}) {
  const [tab, filter] = useState("Active");
  const items = d.incidents.filter(
    (i) => (i.status === "closed") === (tab === "Closed"),
  );
  return (
    <section className="panel feed">
      <header>
        <h2>
          {full ? "Incidents" : "Active incidents"}{" "}
          <span className="badge">{items.length}</span>
        </h2>
        {full ? (
          <select
            aria-label="Incident status"
            value={tab}
            onChange={(e) => filter(e.target.value)}
          >
            <option>Active</option>
            <option>Closed</option>
          </select>
        ) : (
          <button className="link" onClick={() => nav("Incidents")}>
            View all <ArrowRight />
          </button>
        )}
      </header>
      <div className="list">
        {items.map((i) => (
          <div className="event" key={i.id}>
            <button className="row" onClick={() => nav("Assistant", i)}>
              <span className="alert" style={{ color: severity(i) }}>
                <TriangleAlert />
              </span>
              <span className="grow">
                <b>{i.title}</b>
                <small>
                  {i.route
                    ? i.route + " · " + d.routes[i.route][1]
                    : "Validation · " + i.value + " flagged"}
                </small>
                {full && (
                  <small>
                    INC-{i.id} · {i.status} · {timestamp(d, i.opened)}{" "}
                    {i.status === "closed"
                      ? "– " + timestamp(d, i.last_seen)
                      : "IST"}
                  </small>
                )}
              </span>
              <span className="right">
                <b style={{ color: severity(i) }}>{i.severity}</b>
                <small>
                  {i.status === "closed"
                    ? timestamp(d, i.last_seen)
                    : Math.floor((d.state.tick - i.opened) / 2) + "m ago"}
                </small>
              </span>
              {full && <ChevronRight />}
            </button>
            {full && i.status === "open" && (
              <button onClick={() => approve?.(i.id)}>Acknowledge</button>
            )}
          </div>
        ))}
        {!items.length && (
          <div className="empty">
            <ShieldCheck />
            {tab === "Closed"
              ? "No closed incidents"
              : "All monitored signals within limits"}
          </div>
        )}
      </div>
      {!full && (
        <button className="assist" onClick={() => nav("Assistant", items[0])}>
          <Sparkles />
          Investigate with assistant
          <ArrowRight />
        </button>
      )}
    </section>
  );
}
const charts = {
  riders: ["Passengers aboard", "", colors.water],
  ontime: ["On-time service", "%", colors.metro],
  delay: ["Maximum delay", "s", colors.bus],
  load: ["Peak occupancy", "%", colors.metro],
  max_lag_seconds: ["Ingestion lag", "s", colors.metro],
  ms: ["Processing time", "ms", colors.water],
} as const;
function Trend({
  d,
  field = "riders",
  range = 30,
}: {
  d: Data;
  field?: keyof typeof charts;
  range?: number;
}) {
  const [minutes, set] = useState(range);
  const rows = d.series.slice(-minutes * 2);
  const [label, unit, color] = charts[field];
  return (
    <section className="panel trend">
      <header>
        <h2>{label}</h2>
        <select
          aria-label={label + " interval"}
          value={minutes}
          onChange={(e) => set(+e.target.value)}
        >
          {[10, 30, 60].map((v) => (
            <option value={v} key={v}>
              Last {v} min
            </option>
          ))}
        </select>
      </header>
      <Line
        values={rows.map((m) => m[field])}
        color={color}
        unit={unit}
        labels={rows.map((m) => timestamp(d, m.tick))}
      />
    </section>
  );
}
function Pipeline({
  d,
  nav,
  full = false,
}: {
  d: Data;
  nav: Nav;
  full?: boolean;
}) {
  if (full) return <Architecture d={d} />;
  const lag = d.series.at(-1)!.max_lag_seconds;
  const stages = [
    ["Ingestion", Radio, d.state.offset, "messages"],
    ["Bronze", HardDrive, d.balance.bronze, "raw rows"],
    ["Silver", Database, d.balance.silver, "valid events"],
    ["Gold", Layers3, d.gold, "aggregated"],
  ] as const;
  return (
    <section className="panel pipeline">
      <header>
        <h2>{full ? "Local SQLite pipeline" : "Pipeline health"}</h2>
        {full ? (
          <small>5 min windows</small>
        ) : (
          <button className="link" onClick={() => nav("Pipelines")}>
            Details <ArrowRight />
          </button>
        )}
      </header>
      <div className="stages">
        {stages.map(([label, Icon, n, info], i) => (
          <div key={label}>
            <span
              style={{ color: !i && lag > 120 ? colors.bus : colors.metro }}
            >
              <Icon />
            </span>
            {label}
            <small>
              {fmt(n)}
              {full ? " " + info : ""}
            </small>
          </div>
        ))}
      </div>
      <footer>
        <span className={lag > 120 ? "warn" : "ok"}>
          ● {lag > 120 ? "Lag above 120s" : "Within freshness target"}
        </span>
        <small>{d.series.at(-1)!.ms.toFixed(1)} ms / batch</small>
      </footer>
    </section>
  );
}
function History({ d }: { d: Data }) {
  const [route, setRoute] = useState("");
  const [span, setSpan] = useState(60);
  const rows = d.windows.filter(
    (w) => (!route || route === w.route) && w.start > d.state.high - span * 60,
  );

  return (
    <section className="panel">
      <header>
        <h2>Route performance</h2>
        <div className="choices">
          <select
            aria-label="History route"
            value={route}
            onChange={(e) => setRoute(e.target.value)}
          >
            <option value="">All routes</option>
            {Object.keys(d.routes).map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
          <select
            aria-label="History interval"
            value={span}
            onChange={(e) => setSpan(+e.target.value)}
          >
            {[15, 30, 60].map((t) => (
              <option value={t} key={t}>
                {t} min
              </option>
            ))}
          </select>
        </div>
      </header>
      <div
        className="scroll"
        tabIndex={0}
        role="region"
        aria-label="Route results"
      >
        <table>
          <caption>
            Delay measures service against schedule. Lag measures telemetry
            delivery. Load is weighted by capacity.
          </caption>
          <thead>
            <tr>
              {[
                "IST",
                "Corridor",
                "Events",
                "Service delay",
                "Telemetry lag",
                "Δ mean lag",
                "P95 delay",
                "Load",
                "Source",
              ].map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((w) => (
              <tr className={route ? "filtered" : ""} key={w.route + w.start}>
                <td>{clock(w.start)}</td>
                <td style={{ color: colors[d.routes[w.route][0]] }}>
                  {w.route} · {d.routes[w.route][1]}
                </td>
                <td>{w.events}</td>
                <td>{fmt(w.delay_sum / w.events)} s</td>
                <td>{fmt(w.lag_sum / w.events)} s</td>
                <td>
                  {w.lag_change == null
                    ? "—"
                    : fmt(Math.abs(w.lag_change) < 0.05 ? 0 : w.lag_change) +
                      " s"}
                </td>
                <td>{w.p95_delay == null ? "—" : w.p95_delay + " s"}</td>
                <td>
                  {w.occupancy == null ? "—" : fmt(w.occupancy * 100) + "%"}
                </td>
                <td>
                  <span className="engine">{w.engine}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!rows.length && <p className="empty">No windows in this interval.</p>}
      </div>
    </section>
  );
}
function Summary({
  title,
  rows,
}: {
  title: string;
  rows: [string, string | number][];
}) {
  return (
    <section className="panel summary">
      <header>
        <h2>{title}</h2>
      </header>
      {rows.map(([k, v], i) => (
        <div key={i}>
          {k}
          <b>{v}</b>
        </div>
      ))}
    </section>
  );
}
function Chat({ d, incident }: { d: Data; incident?: Incident }) {
  const [history, update] = useState<{ q: string; r: Report }[]>([]);
  const [input, write] = useState("");
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  const [past, setPast] = useState<
    { id: number; incident: number | null; tick: number; mode: string }[]
  >([]);
  const [view, setView] = useState<number | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const thread = useRef<HTMLDivElement>(null);
  async function listReports() {
    try {
      setPast(await api("investigations"));
    } catch (e) {
      fail(String(e));
    }
  }
  async function recall(id: number) {
    if (!id) {
      setView(null);
      return;
    }
    wait(true);
    fail("");
    try {
      const r: Report = await api("investigations/" + id);
      update((prev) => [
        ...prev,
        {
          q:
            "Saved report #" +
            id +
            " · " +
            (r.incident ? "INC-" + r.incident : "Network") +
            " · " +
            timestamp(d, r.tick) +
            " IST",
          r,
        },
      ]);
      setView(id);
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  async function send(q: string) {
    if (busy || !q.trim()) return;
    wait(true);
    fail("");
    try {
      const r = await api("investigate", {
        question: q,
        incident: incident?.id,
      });
      update((prev) => [...prev, { q, r }]);
      write("");
      setView(null);
      await listReports();
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    if (incident) send("Investigate " + incident.title);
    else listReports();
  }, []);
  useEffect(() => {
    const last = thread.current?.querySelector<HTMLElement>(
      "article:last-of-type",
    );
    if (last && thread.current)
      thread.current.scrollTop +=
        last.getBoundingClientRect().top -
        thread.current.getBoundingClientRect().top -
        12;
  }, [history]);
  return (
    <section className="panel chat">
      <header>
        <h2>
          <Sparkles />{" "}
          {incident
            ? "INC-" + incident.id + " · " + incident.title
            : "Network investigation"}
        </h2>
        <div className="choices">
          <select
            disabled={!past.length || busy}
            aria-label="Investigation history"
            value={view ?? ""}
            onChange={(e) => recall(+e.target.value)}
          >
            <option value="">Investigation history</option>
            {past.map((item) => (
              <option key={item.id} value={item.id}>
                #{item.id} ·{" "}
                {item.incident ? "INC-" + item.incident : "Network"} ·{" "}
                {timestamp(d, item.tick)} IST
              </option>
            ))}
          </select>
          <small>
            {d.assistant === "gemini" ? "Gemini · ADK" : "Offline · Rule-based"}
          </small>
        </div>
      </header>
      <div
        ref={thread}
        className="thread"
        tabIndex={0}
        role="region"
        aria-label="Investigation conversation"
      >
        {!history.length && !busy && (
          <div className="empty">
            <Sparkles />
            <h2>Explore the current checkpoint</h2>Ask about active signals,
            supporting evidence or next steps.
          </div>
        )}
        {history.map(({ q, r }, i) => (
          <article key={i}>
            <div className="question">{q}</div>
            <p>{r.answer}</p>
            <small>
              {r.mode} · {r.latency_ms} ms ·{" "}
              {r.tokens === null ? "No token data" : r.tokens + " tokens"}
            </small>
            <Evidence d={d} r={r} />
            <details>
              <summary>Evidence & tool trace ({r.trace.length})</summary>
              {r.findings.map((f) => (
                <p key={f.title}>
                  <b>{f.title}</b>
                  <br />
                  {f.evidence}
                  <br />
                  Hypothesis: {f.hypothesis}
                  <br />
                  {f.check}
                </p>
              ))}
              {r.trace.map((t, j) => (
                <details key={j}>
                  <summary>{t.tool}</summary>
                  <pre tabIndex={0}>{JSON.stringify(t.result, null, 2)}</pre>
                </details>
              ))}
            </details>
          </article>
        ))}
        {busy && <p>Checking evidence…</p>}
        {error && <p role="alert">{error}</p>}
        <div ref={end} />
      </div>
      <div className="prompts">
        {[
          "Compare hypotheses",
          "Summarise all signals",
          "Show evidence",
          "Has this happened before?",
          "What next?",
        ].map((p) => (
          <button key={p} disabled={busy} onClick={() => send(p)}>
            {p}
          </button>
        ))}
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          send(input);
        }}
      >
        <input
          maxLength={500}
          aria-label="Investigation question"
          value={input}
          onChange={(e) => write(e.target.value)}
          placeholder="Ask about a delay, incident or quality check…"
        />
        <button
          className="primary"
          aria-label="Send"
          disabled={busy || !input.trim()}
        >
          <Send />
        </button>
      </form>
    </section>
  );
}
function qualityMessage(text: string) {
  return text.replace(
    /\b(1\d{9})\b/g,
    (_, epoch) =>
      new Date(Number(epoch) * 1000).toLocaleString("en-GB", {
        timeZone: "Asia/Kolkata",
        day: "numeric",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
      }) + " IST",
  );
}
function App() {
  const [d, refresh] = useState<Data>();
  const [page, setPage] = useState<Page>("Overview");
  const [incident, select] = useState<Incident>();
  const [error, fail] = useState("");
  const [actionError, showError] = useState("");
  const [modal, confirm] = useState<{ incident?: number; offset?: number }>();
  const [open, toggle] = useState(false);
  const [busy, wait] = useState(false);
  const version = useRef(0);
  const menu = useRef<HTMLButtonElement>(null);
  const closeMenu = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    closeMenu.current?.focus();
    const desktop = window.matchMedia("(min-width: 1081px)");
    const reset = () => toggle(false);
    desktop.addEventListener("change", reset);
    return () => {
      desktop.removeEventListener("change", reset);
      menu.current?.focus();
    };
  }, [open]);
  useEffect(() => {
    const close = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        toggle(false);
        confirm(undefined);
      }
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, []);
  const nav: Nav = (p, i) => {
    select(i);
    setPage(p);
    toggle(false);
    window.scrollTo(0, 0);
  };
  async function request(path = "state", body?: object) {
    const n = ++version.current;
    if (body) {
      wait(true);
      showError("");
    }
    try {
      const data = await api(path, body);
      if (n === version.current) {
        refresh(data);
        fail("");
      }
    } catch (e) {
      if (n === version.current) (body ? showError : fail)(String(e));
    } finally {
      if (body) wait(false);
    }
  }
  useEffect(() => {
    if (busy) return;
    let stopped = false;
    let id = 0;
    async function poll() {
      await request();
      if (!stopped) id = window.setTimeout(poll, 1500);
    }
    poll();
    return () => {
      stopped = true;
      window.clearTimeout(id);
    };
  }, [busy]);
  if (!d)
    return error ? (
      <div className="empty error" role="alert">
        <TriangleAlert />
        <h2>Connection interrupted</h2>
        <p>{error}</p>Retrying automatically…
        <button onClick={() => request()}>Retry now</button>
      </div>
    ) : (
      <div role="status" className="loading">
        Connecting to the simulation…
      </div>
    );
  const { state: s, evaluation: v } = d;
  const idle = d.mode === "integrated" && !d.worker;
  const playback = idle
    ? d.in_flight
      ? "Batch pending"
      : "Worker idle"
    : !s.speed && d.in_flight
      ? "Pausing…"
      : s.speed
        ? "Running · " + s.speed + "×"
        : "Paused";
  const action = idle
    ? s.speed
      ? "Queue pause for next worker start"
      : "Queue playback for next worker start"
    : s.speed
      ? "Pause simulation"
      : "Resume simulation";
  const control = (speed: number, profile = s.profile) =>
    request("control", { speed, profile });
  const count = d.incidents.filter((i) => i.status !== "closed").length;
  return (
    <>
      {open && (
        <button
          className="shade"
          tabIndex={-1}
          aria-label="Dismiss menu"
          onClick={() => toggle(false)}
        />
      )}
      <aside id="navigation" className={open ? "show" : ""}>
        <div className="logo">
          <svg width="37" height="37" viewBox="0 0 40 40" fill="none">
            <rect width="40" height="40" rx="12" fill="#8de4c1" />
            <g stroke="#102c30" strokeWidth="3.2" strokeLinecap="round">
              <path d="M9 28V12M16 12V28M17 20L28 10M17 20L28 30" />
              <circle cx="29" cy="10" r="2" />
              <circle cx="29" cy="30" r="2" />
            </g>
          </svg>
          <div>
            Kochi<span>TransitOps</span>
          </div>
          <button
            ref={closeMenu}
            className="mobile icon"
            aria-label="Close navigation"
            onClick={() => toggle(false)}
          >
            <X />
          </button>
        </div>
        <nav>
          {pageNames.map((p, i) => {
            const Icon = pages[p];
            return (
              <React.Fragment key={p}>
                {[0, 4, 7].includes(i) && (
                  <small>
                    {i === 0
                      ? "Operations"
                      : i === 4
                        ? "Intelligence"
                        : "System"}
                  </small>
                )}
                <button
                  onClick={() => nav(p)}
                  aria-current={page === p ? "page" : undefined}
                >
                  <Icon />
                  {p}
                  {p === "Incidents" && !!count && (
                    <span className="badge">{count}</span>
                  )}
                </button>
              </React.Fragment>
            );
          })}
        </nav>
        <div className="bottom">
          <button onClick={() => nav("Settings")}>
            <Radio />
            Simulator
            <ChevronsUpDown />
          </button>
          <small>{profiles[s.profile]}</small>
          <div className={idle ? "warn" : "ok"}>
            <i />
            {playback}
          </div>
        </div>
      </aside>
      <main inert={open}>
        <div className="heading">
          <button
            ref={menu}
            aria-controls="navigation"
            aria-expanded={open}
            aria-label="Open navigation"
            className="mobile icon"
            onClick={() => toggle(true)}
          >
            <Menu />
          </button>
          <div>
            <h1>{labels[pageNames.indexOf(page)]}</h1>
            <div className="sub">
              <MapPin />
              Kochi, Kerala <span>·</span>{" "}
              {new Date(
                (d.base + s.tick * 30 + 19800) * 1000,
              ).toLocaleDateString("en-GB", {
                timeZone: "UTC",
                day: "numeric",
                month: "short",
                year: "numeric",
              })}
            </div>
          </div>
          <div className="controls">
            <span className="synthetic">
              <i />
              Synthetic data
            </span>
            {d.mode === "integrated" && (
              <span
                className={idle ? "worker warn" : "worker ok"}
                role="status"
              >
                {idle && !s.speed ? "Pause queued" : playback}
              </span>
            )}
            <strong>
              {timestamp(d, s.tick)} <small>IST</small>
            </strong>
            <button
              className="icon"
              disabled={busy}
              title={action}
              aria-label={action}
              onClick={() => control(s.speed ? 0 : 1)}
            >
              {s.speed ? <Pause /> : <Play />}
            </button>
          </div>
        </div>
        {error && <p role="alert">{error}</p>}
        {actionError && (
          <div className="action-error" role="alert">
            {actionError}
            <button onClick={() => showError("")}>Dismiss</button>
          </div>
        )}
        {(!d.balance.matched || d.balance.last_failure) && (
          <section className="quality-alert" role="alert">
            <b>
              {d.balance.invalid_spark
                ? "Spark values hidden · SQL fallback"
                : !d.balance.matched
                  ? "Reconciliation failed"
                  : "Spark refresh rejected · previous data retained"}
            </b>
            {d.balance.reasons.map((reason) => (
              <p key={reason}>{qualityMessage(reason)}</p>
            ))}
            {d.balance.last_failure && !d.balance.invalid_spark && (
              <p>
                {qualityMessage(d.balance.last_failure)}. Check the source
                window and rerun the Spark refresh.
              </p>
            )}
          </section>
        )}
        {page === "Overview" && (
          <>
            <Stats d={d} />
            <div className="grid">
              <Network d={d} />
              <Feed d={d} nav={nav} />
              <Trend d={d} />
              <Pipeline d={d} nav={nav} />
            </div>
          </>
        )}
        {page === "Incidents" && (
          <>
            <Feed
              full
              d={d}
              nav={nav}
              approve={(incident) => confirm({ incident })}
            />
            <p>
              Open a row to investigate. Acknowledged incidents stay active
              until the signal clears.
            </p>
          </>
        )}
        {page === "Assistant" && (
          <Chat key={incident?.id || 0} d={d} incident={incident} />
        )}
        {page === "Analytics" && (
          <>
            <div className="grid equal">
              {(["riders", "ontime", "delay", "load"] as const).map((f) => (
                <Trend key={f} d={d} field={f} range={60} />
              ))}
            </div>
            <History d={d} />
          </>
        )}
        {page === "Pipelines" && (
          <>
            <Pipeline d={d} nav={nav} full />
            {d.mode === "integrated" && !d.worker && (
              <p role="status">
                Viewing the last committed batch. Playback settings apply when
                the external worker resumes.
              </p>
            )}
            <div className="grid equal">
              <Trend d={d} field="max_lag_seconds" />
              <Summary
                title="Replay checkpoint"
                rows={[
                  ["Next offset", fmt(s.offset)],
                  ["Watermark", clock(s.high - 120) + " IST"],
                  ["Window policy", "5 min · 120s tolerance"],
                  ["Validated events", fmt(d.gold)],
                  ["Dead letters", d.pending],
                ]}
              />
            </div>
            <History d={d} />
          </>
        )}
        {page === "Data quality" && (
          <>
            <div className="grid equal">
              <Summary
                title="Source validation · all messages"
                rows={[
                  ["Bronze", fmt(s.offset)],
                  [
                    "First-pass acceptance",
                    ((100 * d.counts.accepted) / s.offset).toFixed(2) + "%",
                  ],
                  ["Duplicates suppressed", d.counts.duplicate || 0],
                  ["Outside watermark", d.counts.late || 0],
                  ["Schema rejects", d.counts.rejected || 0],
                ]}
              />
              <section className="panel pad">
                <h2>Dead-letter queue</h2>
                <strong>{d.pending} pending</strong>
                <p>
                  Restore missing longitude from the seeded route and replay
                  into Silver and Gold. Original records stay in Bronze.
                </p>
                {s.speed ? (
                  <button onClick={() => control(0)}>Pause to review</button>
                ) : (
                  <button
                    disabled={!d.pending || d.in_flight}
                    onClick={() => confirm({ offset: s.offset })}
                  >
                    {d.in_flight ? "Awaiting batch commit" : "Review recovery"}
                  </button>
                )}
              </section>
            </div>
            {d.audit.length ? (
              <Summary
                title="Action log"
                rows={d.audit.map((a) => [
                  timestamp(d, a.tick) + " IST · " + a.action,
                  "#" + a.target,
                ])}
              />
            ) : (
              <section className="panel empty">No approved actions yet</section>
            )}
          </>
        )}
        {page === "Evaluation" && (
          <>
            <div className="grid equal">
              <Summary
                title="Held-out exact matches"
                rows={[
                  ["v0.6 detector", v.baseline + " / " + v.cases],
                  ["Extended rules", v.matches + " / " + v.cases],
                  ["Baseline median", v.baseline_ms + " ms"],
                  ["Investigation median", v.median_ms + " ms"],
                  ["Gemini tokens", "Not measured"],
                ]}
              />
              <Trend d={d} field="ms" />
            </div>
            <section className="panel pad">
              <h2>Offline evidence checks</h2>
              <p>
                Detection {d.challenge.detection}/{d.challenge.cases} ·
                Supported references {d.challenge.supported}/
                {d.challenge.references} · Hypothesis sets{" "}
                {d.challenge.hypotheses}/{d.challenge.cases} · Abstention
                decisions {d.challenge.abstention_matches}/{d.challenge.cases} ·
                False alarms {d.challenge.false_positives}/
                {d.challenge.negative_cases} negative cases
              </p>
              <h2>How to read these results</h2>
              <p>
                Ten synthetic cases exercise boundary values and combined
                faults. The newer rules cover delay and crowding in addition to
                the four pipeline checks. This local startup comparison measures
                rule coverage, not AI accuracy. Processing time excludes
                database commit and browser latency.
              </p>
            </section>
          </>
        )}
        {page === "Settings" && (
          <>
            <section className="panel pad">
              <h2>Simulation controls</h2>
              <p>
                {d.mode === "integrated"
                  ? "The external worker applies changes between batches. Playback selects the number of 30-second steps in each batch. Start the worker in follow mode for continuous updates."
                  : "One step advances 30 simulated seconds. At 1× this takes four seconds. Changes apply on the next step."}
              </p>
              <h3>Playback</h3>
              <div className="choices">
                {[0, 1, 2, 4].map((x) => (
                  <button
                    key={x}
                    aria-pressed={s.speed === x}
                    onClick={() => control(x)}
                  >
                    {x ? x + "×" : "Paused"}
                  </button>
                ))}
              </div>
              <h3>Scenario</h3>
              <div className="choices">
                {d.profiles.map((p) => (
                  <button
                    key={p}
                    aria-pressed={p === s.profile}
                    onClick={() => control(s.speed, p)}
                  >
                    {profiles[p]}
                  </button>
                ))}
              </div>
            </section>
            <Summary
              title="Local environment"
              rows={[
                ["Source", "Synthetic · seed 71"],
                ["Storage", "SQLite"],
                ["Processing", d.mode],
                ["Assistant", d.assistant],
                ["Time zone", "Asia/Kolkata"],
              ]}
            />
            <p>
              Personal technical prototype. All routes, schedules and movements
              are illustrative. No official service information.
            </p>
          </>
        )}
        {modal && (
          <div className="overlay">
            <section
              role="dialog"
              aria-label="Review action"
              onKeyDown={(e) => {
                if (e.key === "Tab") {
                  e.preventDefault();
                  const buttons = e.currentTarget.querySelectorAll("button");
                  buttons[
                    document.activeElement === buttons[0] ? 1 : 0
                  ].focus();
                }
              }}
              aria-modal="true"
              className="panel pad"
            >
              <h2>
                {modal.incident
                  ? "Acknowledge INC-" + modal.incident + "?"
                  : "Approve GPS recovery?"}
              </h2>
              <p>
                {modal.incident
                  ? "This records your review in the local audit log. No service change will be made."
                  : "Replay " +
                    d.pending +
                    " quarantined messages at checkpoint " +
                    modal.offset +
                    " with reconstructed longitude."}
              </p>
              <div className="choices">
                <button autoFocus onClick={() => confirm(undefined)}>
                  Cancel
                </button>
                <button
                  className="primary"
                  onClick={() => {
                    request("approve", { ...modal, approved: true });
                    confirm(undefined);
                  }}
                >
                  <Check />
                  Approve
                </button>
              </div>
            </section>
          </div>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
