import { Ban, CheckCircle2, CircleDashed, Copy, Github, KeyRound, Plus, XCircle } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { api, getToken, setToken } from "../api";
import { Empty, ErrorBanner, Field, PageHeader, useLoad } from "../components/ui";
import { ago } from "../format";

function BrowserToken() {
  const [token, setTokenValue] = useState(getToken());
  const [result, setResult] = useState<"ok" | "bad" | null>(null);

  async function save(e: FormEvent) {
    e.preventDefault();
    setToken(token.trim());
    try {
      await api.projects();
      setResult("ok");
    } catch {
      setResult("bad");
    }
  }

  return (
    <section className="card" aria-labelledby="browser-token">
      <header className="card__header">
        <div>
          <h2 id="browser-token">This browser</h2>
          <p className="muted">The token this UI uses. Stored in this browser only.</p>
        </div>
      </header>
      <form className="card__body form-grid" onSubmit={save}>
        <Field label="API token" hint="A token from below, or one of DBTUI_API_TOKENS">
          <input
            type="password"
            className="mono"
            value={token}
            onChange={(e) => setTokenValue(e.target.value)}
            autoComplete="off"
          />
        </Field>
        <div className="form-actions">
          <button className="btn btn--primary" type="submit">
            Save and test
          </button>
        </div>
        {result === "ok" && (
          <p className="badge badge--success" role="status">
            <CheckCircle2 size={14} aria-hidden="true" />
            Token works
          </p>
        )}
        {result === "bad" && (
          <p className="badge badge--failed" role="status">
            <XCircle size={14} aria-hidden="true" />
            Token rejected
          </p>
        )}
      </form>
    </section>
  );
}

function ApiTokens() {
  const tokens = useLoad(() => api.tokens());
  const [name, setName] = useState("");
  const [created, setCreated] = useState<{ name: string; token: string } | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function create(e: FormEvent) {
    e.preventDefault();
    try {
      const t = await api.createToken(name.trim());
      setCreated({ name: t.name, token: t.token });
      setCopied(false);
      setName("");
      void tokens.reload();
    } catch (err) {
      setError(err);
    }
  }

  async function copy() {
    if (!created) return;
    await navigator.clipboard.writeText(created.token);
    setCopied(true);
  }

  const revoke = (id: string, tokenName: string) =>
    confirm(`Revoke token ${tokenName}? Anything using it stops working.`) &&
    api.revokeToken(id).then(() => tokens.reload(), setError);

  return (
    <section className="card" aria-labelledby="api-tokens">
      <header className="card__header">
        <div>
          <h2 id="api-tokens">
            <KeyRound size={16} aria-hidden="true" />
            API tokens
          </h2>
          <p className="muted">
            For CI, Airflow and scripts: <code>Authorization: Bearer &lt;token&gt;</code>. Only a hash is stored.
          </p>
        </div>
      </header>
      <div className="card__body">
        <form className="form-grid" onSubmit={create} aria-label="New API token">
          <Field label="Name" hint="Who or what uses it, e.g. airflow-prod">
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={64} required />
          </Field>
          <div className="form-actions">
            <button className="btn btn--secondary" type="submit">
              <Plus size={14} aria-hidden="true" />
              Create token
            </button>
          </div>
        </form>
        {created && (
          <div className="banner banner--notice" role="status">
            <div>
              <p>
                Token <strong>{created.name}</strong> created. Copy it now: it is not shown again.
              </p>
              <div className="reveal">
                <code className="mono">{created.token}</code>
                <button className="btn btn--secondary" type="button" onClick={() => void copy()}>
                  <Copy size={14} aria-hidden="true" />
                  {copied ? "Copied" : "Copy"}
                </button>
              </div>
            </div>
          </div>
        )}
        <ErrorBanner error={tokens.error ?? error} />
      </div>
      {tokens.data?.length === 0 ? (
        <div className="card__body">
          <Empty>No tokens yet.</Empty>
        </div>
      ) : (
        <table className="table table--inner">
          <thead>
            <tr>
              <th>Name</th>
              <th>Token</th>
              <th>Created</th>
              <th>Last used</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {tokens.data?.map((t) => (
              <tr key={t.id}>
                <td>{t.name}</td>
                <td className="mono">{t.prefix}…</td>
                <td className="muted nowrap">{ago(t.created_at)}</td>
                <td className="muted nowrap">{t.last_used_at ? ago(t.last_used_at) : "Never"}</td>
                <td>
                  {t.revoked_at ? (
                    <span className="badge badge--cancelled">
                      <Ban size={14} aria-hidden="true" />
                      Revoked
                    </span>
                  ) : (
                    <span className="badge badge--success">
                      <CheckCircle2 size={14} aria-hidden="true" />
                      Active
                    </span>
                  )}
                </td>
                <td className="cell-actions">
                  {!t.revoked_at && (
                    <button className="btn btn--ghost" type="button" onClick={() => revoke(t.id, t.name)}>
                      Revoke
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function Check({ ok, children }: { ok: boolean; children: ReactNode }) {
  return (
    <li className={`badge ${ok ? "badge--success" : "badge--queued"}`}>
      {ok ? <CheckCircle2 size={14} aria-hidden="true" /> : <CircleDashed size={14} aria-hidden="true" />}
      {children}
    </li>
  );
}

function GitHubApp() {
  const [check, setCheck] = useState(false);
  const status = useLoad(() => api.github(check), [check]);
  const [copied, setCopied] = useState(false);
  const s = status.data;
  return (
    <section className="card" aria-labelledby="github-app">
      <header className="card__header">
        <div>
          <h2 id="github-app">
            <Github size={16} aria-hidden="true" />
            GitHub
          </h2>
          <p className="muted">
            The webhook starts jobs on pull requests and merges. With a GitHub App, results also show as checks on pull
            requests, and projects can clone with the App. Configured with environment variables on the server: see{" "}
            <em>docs/infrastructure/github.md</em>.
          </p>
        </div>
        {s?.configured && (
          <button
            className="btn btn--secondary"
            type="button"
            onClick={() => (check ? void status.reload() : setCheck(true))}
          >
            Test connection
          </button>
        )}
      </header>
      <div className="card__body">
        <ErrorBanner error={status.error} />
        {s && (
          <>
            <ul className="checklist">
              <Check ok={s.webhook_secret_set}>Webhook secret (needed for pull request and merge triggers)</Check>
              <Check ok={s.configured}>
                GitHub App ID and private key (for checks and App access){s.app_id ? `: app ${s.app_id}` : ""}
              </Check>
              <Check ok={s.public_url_set}>Public URL (for the webhook and links from checks)</Check>
              {s.app_name && (
                <Check ok>
                  Connected to{" "}
                  {s.app_url ? (
                    <a href={s.app_url} target="_blank" rel="noreferrer">
                      {s.app_name}
                    </a>
                  ) : (
                    s.app_name
                  )}{" "}
                  on {s.host}
                </Check>
              )}
            </ul>
            {s.error && <ErrorBanner error={s.error} />}
            {s.webhook_url && (
              <div className="field">
                <span className="field__label">Webhook URL</span>
                <div className="reveal">
                  <code className="mono">{s.webhook_url}</code>
                  <button
                    className="btn btn--secondary"
                    type="button"
                    onClick={() => navigator.clipboard.writeText(s.webhook_url!).then(() => setCopied(true))}
                  >
                    <Copy size={14} aria-hidden="true" />
                    {copied ? "Copied" : "Copy"}
                  </button>
                </div>
                <span className="field__hint">
                  Events: Pull request, Push. App permissions: Checks (write), Contents (read), Pull requests (read),
                  Metadata (read).
                </span>
              </div>
            )}
          </>
        )}
      </div>
    </section>
  );
}

export function SettingsPage() {
  return (
    <>
      <PageHeader title="Settings" />
      <BrowserToken />
      <GitHubApp />
      <ApiTokens />
    </>
  );
}
