import { FolderGit2, Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, type Connection, type Project } from "../api";
import { Empty, ErrorBanner, Field, PageHeader, useLoad } from "../components/ui";

function NewProjectForm({ onDone }: { onDone: () => void }) {
  const [form, setForm] = useState({ name: "", git_url: "", subdir: "" });
  const [error, setError] = useState<unknown>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    try { await api.createProject(form); onDone(); } catch (err) { setError(err); }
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
      <div className="form-actions"><button className="btn btn--primary" type="submit">Create project</button></div>
      <ErrorBanner error={error} />
    </form>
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
  const projects = useLoad(() => api.projects());
  const connections = useLoad(() => api.connections());
  const [creating, setCreating] = useState(false);
  const [addingTo, setAddingTo] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const act = (p: Promise<unknown>) => p.then(() => { setError(null); void projects.reload(); }, setError);

  return (
    <>
      <PageHeader title="Projects">
        <button className="btn btn--primary" type="button" onClick={() => setCreating((c) => !c)} aria-expanded={creating}>
          <Plus size={14} aria-hidden="true" />New project
        </button>
      </PageHeader>
      {creating && <NewProjectForm onDone={() => { setCreating(false); void projects.reload(); }} />}
      <ErrorBanner error={projects.error ?? error} />
      {projects.data?.length === 0 && <Empty>No projects yet. A project is a git repository plus the folder that holds <code>dbt_project.yml</code>.</Empty>}
      {projects.data?.map((p) => (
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
              <NewEnvironmentForm project={p} connections={connections.data} onDone={() => { setAddingTo(null); void projects.reload(); }} />
            </div>
          )}
        </section>
      ))}
    </>
  );
}
