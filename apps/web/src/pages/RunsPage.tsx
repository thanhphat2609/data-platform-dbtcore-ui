import { Play, X } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, type Project } from "../api";
import { StatusBadge } from "../components/StatusBadge";
import { Empty, ErrorBanner, Field, PageHeader, useLoad } from "../components/ui";
import { ago, duration, formatSeconds, isActive } from "../format";

function RunJobPanel({ projects, onClose }: { projects: Project[]; onClose: () => void }) {
  const navigate = useNavigate();
  const envs = projects.flatMap((p) => p.environments.map((e) => ({ ...e, projectName: p.name })));
  const [envId, setEnvId] = useState(envs[0]?.id ?? "");
  const [command, setCommand] = useState("build");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const run = await api.triggerRun(envId, command.trim().split(/\s+/));
      navigate(`/runs/${run.id}`);
    } catch (err) { setError(err); setBusy(false); }
  }

  if (envs.length === 0) {
    return (
      <section className="panel" aria-label="Run job">
        <p>No environments yet. <Link to="/projects">Create a project and an environment</Link> first.</p>
      </section>
    );
  }
  return (
    <form className="panel form-grid" onSubmit={submit} aria-label="Run job">
      <Field label="Environment">
        <select value={envId} onChange={(e) => setEnvId(e.target.value)}>
          {envs.map((e) => (
            <option key={e.id} value={e.id}>{e.projectName} / {e.name} ({e.git_branch})</option>
          ))}
        </select>
      </Field>
      <Field label="dbt command" hint="Arguments after `dbt`, e.g. build --select tag:daily">
        <input className="mono" value={command} onChange={(e) => setCommand(e.target.value)} required />
      </Field>
      <div className="form-actions">
        <button className="btn btn--primary" type="submit" disabled={busy}><Play size={14} aria-hidden="true" />Start run</button>
        <button className="btn btn--ghost" type="button" onClick={onClose}><X size={14} aria-hidden="true" />Close</button>
      </div>
      <ErrorBanner error={error} />
    </form>
  );
}

export function RunsPage() {
  const [open, setOpen] = useState(false);
  const runs = useLoad(() => api.runs("?limit=100"), [], 3000, true);
  const projects = useLoad(() => api.projects(), []);
  const list = runs.data ?? [];

  const kpis = useMemo(() => {
    const day = list.filter((r) => Date.now() - Date.parse(r.created_at) < 86_400_000);
    const done = day.filter((r) => r.status === "success" || r.status === "failed");
    const ok = done.filter((r) => r.status === "success").length;
    const secs = day.filter((r) => r.started_at && r.finished_at)
      .map((r) => (Date.parse(r.finished_at!) - Date.parse(r.started_at!)) / 1000).sort((a, b) => a - b);
    const median = secs.length ? secs[Math.floor(secs.length / 2)] : null;
    return {
      count: day.length,
      rate: done.length ? `${Math.round((ok / done.length) * 100)}%` : "—",
      median: median === null ? "—" : formatSeconds(median),
      active: day.filter(isActive).length,
    };
  }, [list]);

  return (
    <>
      <PageHeader title="Runs">
        <button className="btn btn--primary" type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
          <Play size={14} aria-hidden="true" />Run job
        </button>
      </PageHeader>
      {open && projects.data && <RunJobPanel projects={projects.data} onClose={() => setOpen(false)} />}
      <ErrorBanner error={runs.error} />
      <section className="kpis" aria-label="Last 24 hours">
        <div className="kpi"><span>Runs, last 24h</span><strong>{kpis.count}</strong></div>
        <div className="kpi"><span>Success rate</span><strong>{kpis.rate}</strong></div>
        <div className="kpi"><span>Median duration</span><strong>{kpis.median}</strong></div>
        <div className="kpi"><span>Active now</span><strong>{kpis.active}</strong></div>
      </section>
      {runs.data && list.length === 0 ? (
        <Empty>No runs yet. Use <strong>Run job</strong> to start one, or trigger one through the API.</Empty>
      ) : (
        <table className="table">
          <thead>
            <tr><th>Run</th><th>Project / environment</th><th>Command</th><th>Status</th><th>Trigger</th><th>Commit</th><th>Duration</th><th>Started</th></tr>
          </thead>
          <tbody>
            {list.map((r) => (
              <tr key={r.id}>
                <td className="mono"><Link to={`/runs/${r.id}`}>{r.id}</Link></td>
                <td>{r.project_name} <span className="muted">/ {r.environment_name}</span></td>
                <td className="mono">dbt {r.command.join(" ")}</td>
                <td><StatusBadge status={r.status} /></td>
                <td>{r.trigger === "ui" ? "UI" : "API"}</td>
                <td className="mono nowrap" title={r.git_sha ?? undefined}>
                  {r.git_sha ? r.git_sha.slice(0, 7) : "—"} <span className="muted truncate">{r.git_branch}</span>
                </td>
                <td className="mono nowrap">{duration(r)}</td>
                <td className="muted nowrap">{ago(r.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
