import { Ban, CheckCircle2, Copy, KeyRound, Plus, XCircle } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, getToken, setToken } from "../api";
import { Empty, ErrorBanner, Field, PageHeader, useLoad } from "../components/ui";
import { ago } from "../format";

function BrowserToken() {
  const [token, setTokenValue] = useState(getToken());
  const [result, setResult] = useState<"ok" | "bad" | null>(null);

  async function save(e: FormEvent) {
    e.preventDefault();
    setToken(token.trim());
    try { await api.projects(); setResult("ok"); } catch { setResult("bad"); }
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
          <input type="password" className="mono" value={token} onChange={(e) => setTokenValue(e.target.value)} autoComplete="off" />
        </Field>
        <div className="form-actions"><button className="btn btn--primary" type="submit">Save and test</button></div>
        {result === "ok" && <p className="badge badge--success" role="status"><CheckCircle2 size={14} aria-hidden="true" />Token works</p>}
        {result === "bad" && <p className="badge badge--failed" role="status"><XCircle size={14} aria-hidden="true" />Token rejected</p>}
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
    } catch (err) { setError(err); }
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
          <h2 id="api-tokens"><KeyRound size={16} aria-hidden="true" />API tokens</h2>
          <p className="muted">For CI, Airflow and scripts: <code>Authorization: Bearer &lt;token&gt;</code>. Only a hash is stored.</p>
        </div>
      </header>
      <div className="card__body">
        <form className="form-grid" onSubmit={create} aria-label="New API token">
          <Field label="Name" hint="Who or what uses it, e.g. airflow-prod">
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={64} required />
          </Field>
          <div className="form-actions"><button className="btn btn--secondary" type="submit"><Plus size={14} aria-hidden="true" />Create token</button></div>
        </form>
        {created && (
          <div className="banner banner--notice" role="status">
            <div>
              <p>Token <strong>{created.name}</strong> created. Copy it now: it is not shown again.</p>
              <div className="reveal">
                <code className="mono">{created.token}</code>
                <button className="btn btn--secondary" type="button" onClick={() => void copy()}>
                  <Copy size={14} aria-hidden="true" />{copied ? "Copied" : "Copy"}
                </button>
              </div>
            </div>
          </div>
        )}
        <ErrorBanner error={tokens.error ?? error} />
      </div>
      {tokens.data?.length === 0 ? (
        <div className="card__body"><Empty>No tokens yet.</Empty></div>
      ) : (
        <table className="table table--inner">
          <thead><tr><th>Name</th><th>Token</th><th>Created</th><th>Last used</th><th>Status</th><th /></tr></thead>
          <tbody>
            {tokens.data?.map((t) => (
              <tr key={t.id}>
                <td>{t.name}</td>
                <td className="mono">{t.prefix}…</td>
                <td className="muted nowrap">{ago(t.created_at)}</td>
                <td className="muted nowrap">{t.last_used_at ? ago(t.last_used_at) : "Never"}</td>
                <td>
                  {t.revoked_at
                    ? <span className="badge badge--cancelled"><Ban size={14} aria-hidden="true" />Revoked</span>
                    : <span className="badge badge--success"><CheckCircle2 size={14} aria-hidden="true" />Active</span>}
                </td>
                <td className="cell-actions">
                  {!t.revoked_at && (
                    <button className="btn btn--ghost" type="button" onClick={() => revoke(t.id, t.name)}>Revoke</button>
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

export function SettingsPage() {
  return (
    <>
      <PageHeader title="Settings" />
      <BrowserToken />
      <ApiTokens />
    </>
  );
}
