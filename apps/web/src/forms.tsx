import { FormEvent, useState } from "react";
import { api, Datum, Monitor, Overview } from "./core";
import { X, ArrowRight } from "lucide-react";
export function Dialog({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: React.ReactNode;
}) {
  return (
    <div
      className="shade"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) close();
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape") close();
      }}
    >
      <section
        className="dialog"
        role="dialog"
        aria-modal="true"
        aria-label={title}
      >
        <div className="between">
          <h2>{title}</h2>
          <button className="icon" aria-label="Close" onClick={close}>
            <X size={19} />
          </button>
        </div>
        {children}
      </section>
    </div>
  );
}
export function Login({ setup, done }: { setup: boolean; done: () => void }) {
  const [error, setError] = useState("");
  return (
    <main className="login">
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            await api(
              "session",
              Object.fromEntries(new FormData(e.currentTarget)),
            );
            done();
          } catch (e: any) {
            setError(e.message);
          }
        }}
        className="panel"
      >
        <div className="brand">
          <img src="/mark.svg" />
          FicusPulse
        </div>
        <h1>{setup ? "Set up your workspace" : "Welcome back"}</h1>
        <p>
          {setup
            ? "Create the administrator account for this installation."
            : "Sign in to your monitoring workspace."}
        </p>
        {setup && (
          <label>
            Setup key
            <input
              name="setup_key"
              required
              type="password"
              placeholder="FICUSPULSE_SETUP_KEY"
            />
          </label>
        )}
        <label>
          Password
          <input
            required
            minLength={12}
            name="password"
            type="password"
            placeholder="12 characters or more"
          />
        </label>
        {error && <p className="error">{error}</p>}
        <button className="primary">
          {setup ? "Create account" : "Sign in"} <ArrowRight size={16} />
        </button>
      </form>
    </main>
  );
}
export function MonitorForm({
  m,
  url,
  data,
  done,
}: {
  m?: Monitor;
  url?: string;
  data: Overview;
  done: () => void;
}) {
  const [error, setError] = useState(""),
    [rule, setRule] = useState(m?.settings.rule || "majority");
  const cfg = m?.settings || {};
  const [kind, setKind] = useState(cfg.selector ? "browser" : "http");
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const settings: Datum = {
      anomaly: form.has("anomaly"),
      regions: form.getAll("region"),
      rule,
      selector: form.get("selector") || "",
    };
    for (const k of [
      "timeout",
      "interval",
      "threshold",
      "confirm",
      "recovery",
      "cert_days",
      "count",
    ])
      if (form.has(k)) settings[k] = Number(form.get(k));
    try {
      await api(
        m ? "monitors/" + m.id : "monitors",
        { name: form.get("name"), url: form.get("url"), settings },
        m ? "PUT" : "POST",
      );
      done();
    } catch (err: any) {
      setError(err.message);
    }
  }
  return (
    <form onSubmit={save} className="form">
      <label>
        Monitor name
        <input
          autoFocus
          name="name"
          required
          maxLength={80}
          defaultValue={m?.name}
          placeholder="Storefront"
        />
      </label>
      <label>
        Page URL
        <input
          type="url"
          readOnly={!!m}
          name="url"
          defaultValue={m?.url || url}
          required
          placeholder="https://example.com/checkout"
        />
      </label>
      <div className="cols">
        <label>
          Check type
          <select
            disabled={!!m}
            value={kind}
            onChange={(e) => setKind(e.target.value)}
          >
            <option value="http">HTTP response</option>
            <option value="browser">Browser</option>
          </select>
        </label>
        <label>
          Interval (seconds)
          <input
            name="interval"
            type="number"
            min={10}
            max={86400}
            required
            defaultValue={cfg.interval || 60}
          />
        </label>
      </div>
      {kind === "browser" && (
        <label>
          Visible CSS selector
          <input
            name="selector"
            readOnly={!!m}
            required
            placeholder=".product-card"
            defaultValue={cfg.selector}
          />
        </label>
      )}
      <div className="cols">
        <label>
          Timeout (s)
          <input
            name="timeout"
            type="number"
            min={1}
            max={60}
            required
            defaultValue={cfg.timeout || 8}
          />
        </label>
        <label>
          Slow above (ms)
          <input
            name="threshold"
            type="number"
            min={1}
            required
            defaultValue={cfg.threshold || 2000}
          />
        </label>
        <label>
          Slow checks to alert
          <input
            name="confirm"
            type="number"
            min={2}
            max={20}
            required
            defaultValue={cfg.confirm || 3}
          />
        </label>
        <label>
          Successes to recover
          <input
            name="recovery"
            type="number"
            min={1}
            max={20}
            required
            defaultValue={cfg.recovery || 3}
          />
        </label>
        <label>
          Certificate notice (days)
          <input
            name="cert_days"
            type="number"
            min={0}
            max={90}
            required
            defaultValue={cfg.cert_days ?? 7}
          />
        </label>
        <label>
          Regional outage rule
          <select value={rule} onChange={(e) => setRule(e.target.value)}>
            {["majority", "any", "all", "count"].map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
        </label>
        {rule === "count" && (
          <label>
            Failures required
            <input
              type="number"
              name="count"
              min="1"
              required
              defaultValue={cfg.count || 1}
            />
          </label>
        )}
      </div>
      <div className="checks">
        {["local", ...data.agents.map((a) => a.name)].map((r) => (
          <label key={r}>
            <input
              name="region"
              type="checkbox"
              value={r}
              defaultChecked={(cfg.regions || ["local"]).includes(r)}
            />
            {r}
          </label>
        ))}
      </div>
      <label>
        <input
          name="anomaly"
          type="checkbox"
          defaultChecked={cfg.anomaly ?? true}
        />{" "}
        Detect unusual response times
      </label>
      {!m && (
        <label>
          <input type="checkbox" required /> I confirm this page for scheduled
          monitoring.
        </label>
      )}
      {error && (
        <div className="error" role="alert">
          {error}
        </div>
      )}
      <button className="primary">
        {m ? "Save changes" : "Start monitoring"}
      </button>
    </form>
  );
}
