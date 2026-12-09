import { Ban, CheckCircle2, Copy, KeyRound, Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api } from "../../api";
import { access, ROLE_HELP, ROLES, type Role } from "../../api-access";
import { useAuth } from "../../auth";
import { Empty, ErrorBanner, Field, Loading, useLoad } from "../../components/ui";
import { ago } from "../../format";

export function ApiTokens() {
  const { me, can } = useAuth();
  const tokens = useLoad(() => access.tokens());
  const projects = useLoad(() => api.projects());
  const [name, setName] = useState("");
  const [role, setRole] = useState<Role>(me.role);
  const [projectId, setProjectId] = useState("");
  const [created, setCreated] = useState<{ name: string; token: string } | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function create(e: FormEvent) {
    e.preventDefault();
    try {
      const t = await access.createToken(name.trim(), role, projectId);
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
    access.revokeToken(id).then(() => tokens.reload(), setError);

  return (
    <section className="card" aria-labelledby="api-tokens">
      <header className="card__header">
        <div>
          <h2 id="api-tokens">
            <KeyRound size={16} aria-hidden="true" />
            API tokens
          </h2>
          <p className="muted">
            For CI, Airflow and scripts: <code>Authorization: Bearer &lt;token&gt;</code>. Only a hash is stored. A
            token has at most your role, and can be limited to one project.{" "}
            {can("admin") ? "You see everyone's tokens." : "You see your own tokens."}
          </p>
        </div>
      </header>
      <div className="card__body">
        <form className="form-grid" onSubmit={create} aria-label="New API token">
          <Field label="Name" hint="Who or what uses it, e.g. airflow-prod">
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={64} required />
          </Field>
          <Field label="Role" hint={ROLE_HELP[role]}>
            <select value={role} onChange={(e) => setRole(e.target.value as Role)}>
              {ROLES.filter((r) => ROLES.indexOf(r) <= ROLES.indexOf(me.role)).map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
          </Field>
          <Field label="Project" hint="Limited to one project: sees and runs only its jobs, runs and lineage">
            <select value={projectId} onChange={(e) => setProjectId(e.target.value)}>
              <option value="">All projects</option>
              {projects.data?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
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
        <ErrorBanner error={tokens.error} onRetry={tokens.reload} />
        <ErrorBanner error={error} />
        {tokens.loading && <Loading what="tokens" />}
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
              <th>Role</th>
              <th>Project</th>
              {can("admin") && <th>Owner</th>}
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
                <td>{t.role}</td>
                <td>{t.project_name ?? <span className="muted">All</span>}</td>
                {can("admin") && <td className="muted">{t.owner_email ?? "—"}</td>}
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
