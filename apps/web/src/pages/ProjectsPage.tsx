import { CheckCircle2, Copy, FolderGit2, KeyRound, Pencil, PlugZap, Plus, RefreshCw, Trash2, X, XCircle } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, type AccessCheck, type Connection, type GitAuth, type Project, type ProjectPatch } from "../api";
import { Empty, ErrorBanner, Field, PageHeader, useLoad } from "../components/ui";
import { GIT_AUTH_LABEL } from "../format";
import { useProject } from "../project";

const ACCESS_HINT: Record<GitAuth, string> = {
  none: "Public repository, or one this server can already reach",
  deploy_key: "We generate an SSH key; add its public half to the repository (read-only). Needs a git@… URL",
  token: "HTTPS token with read access, e.g. a GitHub fine-grained token. Needs an https:// URL",
  github_app: "Short-lived tokens from the GitHub App configured in Settings. Needs an https://github.com/… URL",
};

function AccessFields({ mode, setMode, token, setToken, username, setUsername, tokenSet }: {
  mode: GitAuth; setMode: (m: GitAuth) => void; token: string; setToken: (t: string) => void;
  username: string; setUsername: (u: string) => void; tokenSet: boolean;
}) {
  return (
    <>
      <Field label="Repository access" hint={ACCESS_HINT[mode]}>
        <select value={mode} onChange={(e) => setMode(e.target.value as GitAuth)}>
          {(Object.keys(ACCESS_HINT) as GitAuth[]).map((m) => <option key={m} value={m}>{GIT_AUTH_LABEL[m]}</option>)}
        </select>
      </Field>
      {mode === "token" && (
        <>
          <Field label="Token" hint={tokenSet ? "Stored. Leave empty to keep it" : "Stored encrypted; never shown again"}>
            <input type="password" className="mono" value={token} autoComplete="off"
              onChange={(e) => setToken(e.target.value)} required={!tokenSet} />
          </Field>
          <Field label="Username" hint="Leave empty for GitHub (x-access-token)">
            <input className="mono" value={username} autoComplete="off" onChange={(e) => setUsername(e.target.value)} />
          </Field>
        </>
      )}
    </>
  );
}

function NewProjectForm({ onDone }: { onDone: (p: Project) => void }) {
  const [form, setForm] = useState({ name: "", git_url: "", subdir: "" });
  const [mode, setMode] = useState<GitAuth>("none");
  const [token, setToken] = useState("");
  const [username, setUsername] = useState("");
  const [error, setError] = useState<unknown>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      onDone(await api.createProject({
        ...form, git_auth: mode, ...(mode === "token" ? { git_token: token, git_username: username } : {}),
      }));
    } catch (err) { setError(err); }
  }
  return (
    <form className="panel form-grid" onSubmit={submit} aria-label="New project">
      <Field label="Name" hint="Lowercase, e.g. marketing-analytics">
        <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
      </Field>
      <Field label="Git repository" hint="https://… or git@… URL">
        <input className="mono" value={form.git_url} onChange={(e) => setForm({ ...form, git_url: e.target.value })} required />
      </Field>
      <Field label="Folder with dbt_project.yml" hint="Leave empty for the repository root">
        <input className="mono" value={form.subdir} onChange={(e) => setForm({ ...form, subdir: e.target.value })} />
      </Field>
      <AccessFields mode={mode} setMode={setMode} token={token} setToken={setToken}
        username={username} setUsername={setUsername} tokenSet={false} />
      <div className="form-actions form-grid__wide"><button className="btn btn--primary" type="submit">Create project</button></div>
      <div className="form-grid__wide"><ErrorBanner error={error} /></div>
    </form>
  );
}

function AccessEditor({ project, onDone, onCancel }: { project: Project; onDone: () => void; onCancel: () => void }) {
  const [gitUrl, setGitUrl] = useState(project.git_url);
  const [subdir, setSubdir] = useState(project.subdir);
  const [mode, setMode] = useState<GitAuth>(project.git_auth);
  const [token, setToken] = useState("");
  const [username, setUsername] = useState("");
  const [error, setError] = useState<unknown>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body: ProjectPatch = { git_url: gitUrl, subdir, git_auth: mode };
    if (mode === "token" && token) body.git_token = token;
    if (mode === "token" && username) body.git_username = username;
    try { await api.updateProject(project.id, body); onDone(); } catch (err) { setError(err); }
  }
  return (
    <form className="form-grid" onSubmit={submit} aria-label={`Repository settings for ${project.name}`}>
      <Field label="Git repository">
        <input className="mono" value={gitUrl} onChange={(e) => setGitUrl(e.target.value)} required />
      </Field>
      <Field label="Folder with dbt_project.yml">
        <input className="mono" value={subdir} onChange={(e) => setSubdir(e.target.value)} />
      </Field>
      <AccessFields mode={mode} setMode={setMode} token={token} setToken={setToken} username={username}
        setUsername={setUsername} tokenSet={project.git_auth === "token" && project.git_credentials_set} />
      <div className="form-actions form-grid__wide">
        <button className="btn btn--primary" type="submit">Save</button>
        <button className="btn btn--ghost" type="button" onClick={onCancel}><X size={14} aria-hidden="true" />Cancel</button>
      </div>
      <div className="form-grid__wide"><ErrorBanner error={error} /></div>
    </form>
  );
}

function RepoAccess({ project, onChanged }: { project: Project; onChanged: () => void }) {
  const [editing, setEditing] = useState(false);
  const [checking, setChecking] = useState(false);
  const [result, setResult] = useState<AccessCheck | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function check() {
    setChecking(true); setResult(null);
    try { setResult(await api.checkAccess(project.id)); } catch (err) { setError(err); } finally { setChecking(false); }
  }
  async function regenerate() {
    if (!confirm("Generate a new deploy key? The old one stops working once you remove it from the repository.")) return;
    try { await api.updateProject(project.id, { regenerate_deploy_key: true }); onChanged(); } catch (err) { setError(err); }
  }
  return (
    <div className="card__body repo-access">
      <div className="repo-access__row">
        <span className="field__label">Repository access</span>
        <span className="pill"><KeyRound size={12} aria-hidden="true" /> {GIT_AUTH_LABEL[project.git_auth]}</span>
        {project.github_repo && <span className="muted small">GitHub · {project.github_repo}</span>}
        <div className="toolbar__actions">
          <button className="btn btn--secondary" type="button" onClick={() => void check()} disabled={checking}>
            <PlugZap size={14} aria-hidden="true" />{checking ? "Checking…" : "Check access"}
          </button>
          <button className="btn btn--ghost" type="button" onClick={() => setEditing((v) => !v)} aria-expanded={editing}>
            <Pencil size={14} aria-hidden="true" />Edit
          </button>
        </div>
      </div>
      {result && (
        <p className={`badge ${result.ok ? "badge--success" : "badge--failed"}`} role="status">
          {result.ok ? <CheckCircle2 size={14} aria-hidden="true" /> : <XCircle size={14} aria-hidden="true" />}
          {result.message}
        </p>
      )}
      {project.git_auth === "deploy_key" && project.git_public_key && (
        <div className="deploy-key">
          <p className="small">
            Add this key to the repository as a <strong>read-only deploy key</strong>
            {project.github_repo ? <> (GitHub: <em>Settings → Deploy keys → Add deploy key</em>)</> : null}:
          </p>
          <div className="reveal">
            <code className="mono">{project.git_public_key}</code>
            <button className="btn btn--secondary" type="button"
              onClick={() => navigator.clipboard.writeText(project.git_public_key!).then(() => setCopied(true))}>
              <Copy size={14} aria-hidden="true" />{copied ? "Copied" : "Copy"}
            </button>
            <button className="btn btn--ghost" type="button" onClick={() => void regenerate()}>
              <RefreshCw size={14} aria-hidden="true" />New key
            </button>
          </div>
        </div>
      )}
      {editing && <AccessEditor project={project} onCancel={() => setEditing(false)}
        onDone={() => { setEditing(false); setResult(null); onChanged(); }} />}
      <ErrorBanner error={error} />
    </div>
  );
}

function NewEnvironmentForm({ project, connections, onDone }: { project: Project; connections: Connection[]; onDone: () => void }) {
  const [form, setForm] = useState({ name: "", git_branch: "main", connection_id: connections[0]?.id ?? "", target_schema: "", threads: 4 });
  const [error, setError] = useState<unknown>(null);
  if (connections.length === 0) {
    return <p className="muted">Add a <Link to="/connections">connection</Link> before creating environments.</p>;
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    try { await api.createEnvironment(project.id, form); onDone(); } catch (err) { setError(err); }
  }
  return (
    <form className="form-grid form-grid--inline" onSubmit={submit} aria-label={`New environment for ${project.name}`}>
      <Field label="Environment" hint="Also the dbt target name">
        <input value={form.name} placeholder="qa" onChange={(e) => setForm({ ...form, name: e.target.value })} required />
      </Field>
      <Field label="Branch">
        <input className="mono" value={form.git_branch} onChange={(e) => setForm({ ...form, git_branch: e.target.value })} required />
      </Field>
      <Field label="Connection">
        <select value={form.connection_id} onChange={(e) => setForm({ ...form, connection_id: e.target.value })}>
          {connections.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.adapter})</option>)}
        </select>
      </Field>
      <Field label="Target schema">
        <input className="mono" value={form.target_schema} placeholder="analytics_qa" onChange={(e) => setForm({ ...form, target_schema: e.target.value })} required />
      </Field>
      <Field label="Threads">
        <input type="number" min={1} max={64} value={form.threads} onChange={(e) => setForm({ ...form, threads: Number(e.target.value) })} />
      </Field>
      <div className="form-actions"><button className="btn btn--secondary" type="submit"><Plus size={14} aria-hidden="true" />Add</button></div>
      <ErrorBanner error={error} />
    </form>
  );
}

export function ProjectsPage() {
  const { projects: all, project: selected, setProjectId, reload } = useProject();
  const connections = useLoad(() => api.connections());
  const [creating, setCreating] = useState(false);
  const [addingTo, setAddingTo] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const act = (p: Promise<unknown>) => p.then(() => { setError(null); void reload(); }, setError);
  const shown = selected ? [selected] : all;

  return (
    <>
      <PageHeader title="Projects">
        <button className="btn btn--primary" type="button" onClick={() => setCreating((c) => !c)} aria-expanded={creating}>
          <Plus size={14} aria-hidden="true" />New project
        </button>
      </PageHeader>
      {creating && <NewProjectForm onDone={(p) => { setCreating(false); void reload().then(() => setProjectId(p.id)); }} />}
      <ErrorBanner error={error} />
      {selected && all && all.length > 1 && (
        <p className="muted small">Showing {selected.name}. <button className="link-button" type="button" onClick={() => setProjectId("")}>Show all projects</button></p>
      )}
      {all?.length === 0 && <Empty>No projects yet. A project is a git repository plus the folder that holds <code>dbt_project.yml</code>.</Empty>}
      {shown?.map((p) => (
        <section key={p.id} className="card" aria-label={`Project ${p.name}`}>
          <header className="card__header">
            <div>
              <h2><FolderGit2 size={16} aria-hidden="true" />{p.name}</h2>
              <p className="mono muted">{p.git_url}{p.subdir ? ` · ${p.subdir}` : ""}</p>
            </div>
            <div className="toolbar__actions">
              <button className="btn btn--secondary" type="button" onClick={() => setAddingTo(addingTo === p.id ? null : p.id)}>
                <Plus size={14} aria-hidden="true" />Environment
              </button>
              <button className="btn btn--icon" type="button" aria-label={`Delete project ${p.name}`}
                onClick={() => confirm(`Delete project ${p.name}?`) && act(api.deleteProject(p.id))}>
                <Trash2 size={14} aria-hidden="true" />
              </button>
            </div>
          </header>
          <RepoAccess project={p} onChanged={() => void reload()} />
          {p.environments.length > 0 ? (
            <table className="table table--inner">
              <thead><tr><th>Environment</th><th>Branch</th><th>Connection</th><th>Target schema</th><th>Threads</th><th /></tr></thead>
              <tbody>
                {p.environments.map((e) => (
                  <tr key={e.id}>
                    <td><span className="pill">{e.name}</span></td>
                    <td className="mono">{e.git_branch}</td>
                    <td>{e.connection_name}</td>
                    <td className="mono">{e.target_schema}</td>
                    <td className="mono">{e.threads}</td>
                    <td className="cell-actions">
                      <button className="btn btn--icon" type="button" aria-label={`Delete environment ${e.name}`}
                        onClick={() => confirm(`Delete environment ${e.name}?`) && act(api.deleteEnvironment(e.id))}>
                        <Trash2 size={14} aria-hidden="true" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <p className="muted card__body">No environments. Add one (for example qa and prod) to run this project.</p>}
          {addingTo === p.id && connections.data && (
            <div className="card__body">
              <NewEnvironmentForm project={p} connections={connections.data} onDone={() => { setAddingTo(null); void reload(); }} />
            </div>
          )}
        </section>
      ))}
    </>
  );
}
