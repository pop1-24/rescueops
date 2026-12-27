import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

type Counts = Record<string, number>;
type Report = {
  optouts: number;
  events: number;
  conversations: number;
  contacted: number;
  waiting: number;
  resolved: number;
  requested: number;
  escalated: number;
  median: number | null;
  outcomes: Counts;
  languages: Record<string, Counts>;
  usage: {
    calls: number;
    priced: number;
    inputs: number | null;
    outputs: number | null;
    cost: number | null;
  };
};
type Row = {
  awb: string;
  brand: string;
  reason: string;
  attempt: number;
  status: string;
  outcome: string | null;
  lang: string;
  updated: number;
};
type List = { total: number; rows: Row[]; brands: string[] };
type Detail = Row & {
  city: string;
  attempted: string;
  proposal: string;
  fields: Record<string, string>;
  messages: { role: string; text: string; at: number }[];
  writes: { kind: string; state: string }[];
  timeline: { event: string; at: number; source_at: string | null }[];
};
const pages = ["Dashboard", "Shipments", "Inbox", "Customer chat", "Reports"];
const reasons: Record<string, string> = {
  CUSTOMER_NOT_REACHABLE: "Customer unreachable",
  ADDRESS_ISSUE: "Address issue",
  FUTURE_DELIVERY_REQUESTED: "Future delivery",
  CUSTOMER_REFUSED: "Customer refused",
  COD_NOT_READY: "COD not ready",
};
const labels: Record<string, string> = {
  ops: "Human review",
  waiting: "Awaiting reply",
  blocked: "Opted out",
  closed: "Closed",
  processing: "Processing",
  active: "Active & review",
  new: "Not contacted",
  en: "English",
  hi: "Hindi",
  ta: "Tamil",
  hinglish: "Hinglish",
  retry: "New delivery slot",
  prepaid: "Prepaid request",
  reattempt: "Re-attempt",
  rto: "RTO",
  no_reply: "No response",
  takeover: "Operator takeover",
  confirm: "Confirm address",
  opt_out: "Opt-out",
  unknown: "Unknown",
  miss: "Contact retry",
  cash: "COD payment",
  pay: "Prepaid switch",
  pin: "PIN correction",
  no_promise: "Concession declined",
  close_politely: "Chat ended",
  refused: "Delivery declined",
};
function label(k: string | null) {
  return !k
    ? "—"
    : labels[k] ||
        reasons[k] ||
        k[0].toUpperCase() + k.slice(1).replaceAll("_", " ");
}
const stamp = (v: number | string) =>
  new Date(typeof v === "number" ? v * 1000 : v).toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "Asia/Kolkata",
  });
const money = (v: number | null) =>
  v == null ? "Unavailable" : "$" + v.toFixed(6);
const pct = (x: number, y: number) =>
  y ? ((100 * x) / y).toFixed(1) + "%" : "—";
function duration(v: number | null) {
  return v == null
    ? "—"
    : v < 60
      ? Math.round(v) + "s"
      : v < 3600
        ? Math.floor(v / 60) + "m"
        : (v / 3600).toFixed(1) + "h";
}
async function api<T>(path: string, body?: object): Promise<T> {
  const res = await fetch("/api/desk/" + path, {
    method: body ? "POST" : "GET",
    headers: { "Content-Type": "application/json", "X-RescueOps": "desk" },
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store",
  });
  if (!res.ok)
    throw Error(
      (await res.json().catch(() => null))?.detail ||
        "Desk unavailable. Check the backend.",
    );
  return res.json();
}
function useData<T>(path: string, version: number) {
  const [data, set] = useState<T>(),
    [error, fail] = useState("");
  useEffect(() => {
    let live = true,
      running = false;
    set(undefined);
    fail("");
    async function load() {
      if (running) return;
      running = true;
      try {
        const result = await api<T>(path);
        if (live) {
          set(result);
          fail("");
        }
      } catch (e) {
        if (live) fail((e as Error).message);
      } finally {
        running = false;
      }
    }
    load();
    const id = setInterval(load, 10000);
    return () => {
      live = false;
      clearInterval(id);
    };
  }, [path, version]);
  return { data, error };
}
function Notice({ error }: { error: string }) {
  return (
    <div className={error ? "notice error" : "notice"} role="status">
      {error || "Loading records…"}
    </div>
  );
}
function Stats({ r }: { r: Report }) {
  return (
    <div className="stats">
      {[
        ["Total NDR events", r.events],
        ["Contacted", r.contacted],
        ["Awaiting response", r.waiting],
        ["Resolved", r.resolved],
        ["Human escalations", r.escalated],
        ["Median resolution", duration(r.median)],
      ].map(([name, n]) => (
        <div key={name}>
          <small>{name}</small>
          <strong>{n.toLocaleString("en-IN")}</strong>
        </div>
      ))}
    </div>
  );
}
function Outcomes({ r }: { r: Report }) {
  const o = r.outcomes;
  return (
    <div className="outcomes">
      {[
        ["Retry requests", r.requested],
        ["Verified retries", o.reattempt],
        ["Address updates", o.address_update],
        ["Prepaid switches", o.prepaid],
        ["RTO requests confirmed", o.rto],
        ["Opt-outs", r.optouts],
      ].map(([name, n]) => (
        <span key={name}>
          {name} <b>{n || 0}</b>
        </span>
      ))}
    </div>
  );
}
function Reports({ r }: { r: Report }) {
  const u = r.usage,
    o = r.outcomes;
  const saved = (o.reattempt || 0) + (o.address_update || 0) + (o.prepaid || 0);
  return (
    <>
      <Stats r={r} />
      <Outcomes r={r} />
      <div className="grid gap-4 md:grid-cols-2">
        <section>
          <h2>Handling & model usage</h2>
          <dl>
            {Object.entries({
              "Escalation rate": pct(r.escalated, r.conversations),
              "Verified resolution rate": pct(r.resolved, r.contacted),
              "Recovery proxy / contacted": pct(saved, r.contacted),
              "Median time to resolution": duration(r.median),
              "Model calls with usage": u.priced + " of " + u.calls,
              "Input / output tokens":
                u.inputs == null ? "Unavailable" : u.inputs + " / " + u.outputs,
              "Recorded cost estimate (USD)": money(u.cost),
              "Cost per verified resolution": money(
                r.resolved && u.cost != null && u.calls === u.priced
                  ? u.cost / r.resolved
                  : null,
              ),
            }).map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
        </section>
        <section>
          <h2>Conversation breakdown</h2>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Outcome or state</th>
                  {Object.keys(r.languages).map((l) => (
                    <th key={l}>{label(l)}</th>
                  ))}
                  <th>Total</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(o).map(([k, v]) => (
                  <tr key={k}>
                    <td>{label(k)}</td>
                    {Object.entries(r.languages).map(([l, c]) => (
                      <td key={l}>{c[k] || 0}</td>
                    ))}
                    <td>
                      <b>{v}</b>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!r.conversations && <p>No conversations yet.</p>}
        </section>
      </div>
      <section className="notes">
        <h2>How to read this report</h2>
        <p>
          Contacted counts conversations with a stored opener. Resolution time
          runs from opener to confirmed change. Resolved includes verified
          retries, address updates, prepaid switches and returns.
        </p>
        <p>
          Recovery is a proxy for interventions excluding returns. Delivery and
          savings are unverified. Model estimates use recorded tokens only.
          Missing usage is excluded.
        </p>
      </section>
    </>
  );
}
function Status({ s }: { s: string }) {
  return <span className={"status " + s}>{label(s)}</span>;
}
function Queue({
  mode,
  open,
  version,
}: {
  mode: string;
  open: (a: string) => void;
  version: number;
}) {
  const [filters, set] = useState<Record<string, string>>({
    status: mode === "Inbox" ? "active" : "",
  });
  const [page, go] = useState(1);
  const { data: d, error } = useData<List>(
    "shipments?" + new URLSearchParams({ ...filters, page: String(page) }),
    version,
  );
  const brands = useRef<string[]>([]);
  if (d) brands.current = d.brands;
  function change(k: string, v: string) {
    set({ ...filters, [k]: v });
    go(1);
  }
  const sim = mode === "Customer chat";
  return (
    <section>
      <div className="bar">
        <h2>
          {sim
            ? "Select a development shipment"
            : mode === "Inbox"
              ? "Conversation queue"
              : "Shipment queue"}
        </h2>
        <small>{d ? d.total.toLocaleString("en-IN") + " shipments" : ""}</small>
      </div>
      <div className="filters">
        <input
          type="search"
          placeholder="Search AWB"
          aria-label="Search AWB"
          value={filters.q || ""}
          onChange={(e) => change("q", e.target.value)}
        />
        {Object.entries({
          brand: brands.current,
          reason: Object.keys(reasons),
          status: [
            "active",
            "waiting",
            "ops",
            "processing",
            "closed",
            "blocked",
            "new",
          ],
          lang: ["en", "hi", "hinglish", "ta", "unknown"],
        }).map(([k, list]) => (
          <select
            key={k}
            aria-label={k}
            value={filters[k] || ""}
            onChange={(e) => change(k, e.target.value)}
          >
            <option value="">
              All{" "}
              {k === "lang"
                ? "languages"
                : k === "status"
                  ? "statuses"
                  : k + "s"}
            </option>
            {list.map((v) => (
              <option key={v} value={v}>
                {k === "brand" ? v : label(v)}
              </option>
            ))}
          </select>
        ))}
        <button
          className="link"
          onClick={() => {
            set({});
            go(1);
          }}
        >
          Clear
        </button>
      </div>
      {error || !d ? (
        <Notice error={error} />
      ) : !d.rows.length ? (
        <div className="notice">
          No matching shipments. Try clearing the filters or wait for the next
          feed sync.
        </div>
      ) : (
        <>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "AWB",
                    "Brand",
                    "NDR reason",
                    "Attempt",
                    "Language",
                    "Status",
                    "Outcome",
                    "Updated (IST)",
                  ].map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {d.rows.map((r) => (
                  <tr className="click" key={r.awb} onClick={() => open(r.awb)}>
                    <td>
                      <button className="awb">{r.awb}</button>
                    </td>
                    <td>{r.brand}</td>
                    <td>{label(r.reason)}</td>
                    <td>{r.attempt}</td>
                    <td>{label(r.lang)}</td>
                    <td>
                      <Status s={r.status} />
                    </td>
                    <td>{label(r.outcome)}</td>
                    <td>{stamp(r.updated)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <footer>
            <small>
              {(page - 1) * 20 + 1}–{Math.min(page * 20, d.total)} of {d.total}
            </small>
            <button disabled={page === 1} onClick={() => go(page - 1)}>
              Previous
            </button>
            <span>Page {page}</span>
            <button
              disabled={page * 20 >= d.total}
              onClick={() => go(page + 1)}
            >
              Next
            </button>
          </footer>
        </>
      )}
    </section>
  );
}
function Conversation({
  awb,
  sim,
  swap,
  back,
}: {
  awb: string;
  sim: boolean;
  swap: () => void;
  back: () => void;
}) {
  const [v, refresh] = useState(0),
    [busy, working] = useState(false),
    [error, fail] = useState(""),
    [text, type] = useState("");
  const path = "shipments/" + encodeURIComponent(awb);
  const { data: d, error: network } = useData<Detail>(path, v);
  const area = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (area.current) area.current.scrollTop = area.current.scrollHeight;
  }, [d?.messages.length]);
  async function action(route: string) {
    working(true);
    fail("");
    try {
      await api(
        path + "/" + route,
        route.startsWith("messages")
          ? { text, nonce: crypto.randomUUID() }
          : {},
      );
      type("");
      refresh((x) => x + 1);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      working(false);
    }
  }
  if (!d || network)
    return (
      <>
        <button onClick={back}>Back to list</button>
        <Notice error={network} />
      </>
    );
  const bot = ["waiting", "processing"].includes(d.status),
    canSend = sim ? ["waiting", "ops"].includes(d.status) : d.status === "ops";
  return (
    <>
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <button onClick={back}>← Back to list</button>
        <b>{awb}</b>
        <Status s={d.status} />
        <button className="ml-auto" onClick={swap}>
          {sim ? "View in inbox" : "Open customer chat"}
        </button>
      </div>
      <div className="detail">
        <div>
          <section>
            <div className="bar">
              <h2>{sim ? "Customer simulator" : "Conversation"}</h2>
              <small>Automation {bot ? "active" : "off"}</small>
            </div>
            {sim && (
              <p className="hint">
                Development tenant · Actions update the sandbox. Personal
                details are masked.
              </p>
            )}
            <div className="transcript" ref={area}>
              {d.messages.map((m, i) => (
                <article
                  key={i}
                  className={(m.role === "customer") === sim ? "mine" : ""}
                >
                  <small>
                    {m.role === "bot" ? "RescueOps" : label(m.role)} ·{" "}
                    {stamp(m.at)}
                  </small>
                  <div>{m.text}</div>
                </article>
              ))}
              {!d.messages.length && <p>No messages yet.</p>}
            </div>
            {error && <Notice error={error} />}
            <div className="compose">
              {d.status === "new" ? (
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => action("start")}
                >
                  Start conversation
                </button>
              ) : canSend ? (
                <form
                  className="flex gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (text.trim() && !busy)
                      action("messages?customer=" + sim);
                  }}
                >
                  <input
                    className="grow min-w-0"
                    maxLength={3000}
                    placeholder={sim ? "Type as customer" : "Reply as operator"}
                    value={text}
                    onChange={(e) => type(e.target.value)}
                  />
                  <button className="primary" disabled={busy || !text.trim()}>
                    {busy ? "Sending…" : "Send"}
                  </button>
                </form>
              ) : bot && !sim ? (
                <div className="flex justify-between items-center">
                  <small>Takeover stops bot replies and reminders.</small>
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() => action("takeover")}
                  >
                    Take over
                  </button>
                </div>
              ) : (
                <small>
                  {d.status === "blocked"
                    ? "Opted out. Messaging disabled."
                    : d.status === "processing"
                      ? "Processing customer message…"
                      : "Conversation closed."}
                </small>
              )}
            </div>
          </section>
          <section className="mt-4">
            <h2>Event timeline</h2>
            {d.timeline.map((e, i) => (
              <div className="event" key={i}>
                <small>{stamp(e.source_at || e.at)}</small>
                {e.event.replaceAll(".", " · ").replaceAll("_", " ")}
              </div>
            ))}
          </section>
        </div>
        <aside>
          <section>
            <h2>Shipment details</h2>
            <dl>
              {Object.entries({
                Brand: d.brand,
                City: d.city,
                Reason: label(d.reason),
                Attempt: d.attempt,
                "Failed at": stamp(d.attempted),
                Language: label(d.lang),
              }).map(([k, v]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
          </section>
          <section className="mt-4">
            <h2>Resolution</h2>
            <dl>
              <div>
                <dt>Latest step</dt>
                <dd>{label(d.proposal)}</dd>
              </div>
              {Object.entries(d.fields).map(([k, v]) => (
                <div key={k}>
                  <dt>{label(k)}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
              <div>
                <dt>{d.status === "ops" ? "Review reason" : "Outcome"}</dt>
                <dd>{label(d.outcome)}</dd>
              </div>
            </dl>
            <h2>TMS write-back</h2>
            {d.writes.map((w, i) => (
              <div className="event" key={i}>
                {label(w.kind)}
                <b>
                  {w.state === "unknown"
                    ? "Reconciliation pending"
                    : label(w.state)}
                </b>
              </div>
            ))}
            {!d.writes.length && <p>No writes recorded.</p>}
          </section>
        </aside>
      </div>
    </>
  );
}
function App() {
  const [route, navigate] = useState(location.hash.slice(1));
  const [v, refresh] = useState(0);
  useEffect(() => {
    window.onhashchange = () => navigate(location.hash.slice(1));
  }, []);
  const [index, awb] = route.split("/");
  const page = pages[Number(index)] || pages[0],
    sim = page === "Customer chat";
  const { data: r, error } = useData<Report>(
    "reports",
    v + (Number(index) || 0) * 1000,
  );
  return (
    <>
      <header>
        <div className="shell">
          <a href="#0" className="logo">
            Rescue<span>Ops</span>
          </a>
          <nav>
            {pages.map((p, i) => (
              <a
                key={p}
                className={page === p ? "selected" : ""}
                href={"#" + i}
              >
                {p}
              </a>
            ))}
          </nav>
          <small>Development · IST</small>
        </div>
      </header>
      <main className="shell">
        <div className="title">
          <h1>{page}</h1>
          {!awb && (
            <button onClick={() => refresh((x) => x + 1)}>Refresh</button>
          )}
        </div>
        {awb ? (
          <Conversation
            key={route}
            awb={awb}
            sim={sim}
            swap={() => (location.hash = (sim ? "2" : "3") + "/" + awb)}
            back={() => (location.hash = index)}
          />
        ) : (
          <>
            {["Dashboard", "Reports"].includes(page) &&
              (error || !r ? (
                <Notice error={error} />
              ) : page === "Reports" ? (
                <Reports r={r} />
              ) : (
                <>
                  <Stats r={r} />
                  <Outcomes r={r} />
                  <div className="summary">
                    Model usage:{" "}
                    {r.usage.priced
                      ? r.usage.inputs +
                        " input / " +
                        r.usage.outputs +
                        " output tokens"
                      : "No recorded tokens"}{" "}
                    · Estimated cost: {money(r.usage.cost)} · Verified changes
                    do not establish delivery.
                  </div>
                </>
              ))}
            {page !== "Reports" && (
              <Queue
                key={page}
                mode={page}
                version={v}
                open={(a) => (location.hash = (index || "0") + "/" + a)}
              />
            )}
          </>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
