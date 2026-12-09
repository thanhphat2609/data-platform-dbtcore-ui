import { Can } from "../auth";
import { GitPullRequest, LayoutList, Play, X } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, type Job, type Project } from "../api";
import { StatusBadge } from "../components/StatusBadge";
import { Empty, ErrorBanner, Field, Loading, PageHeader, useLoad } from "../components/ui";
import { TRIGGER_LABEL, ago, duration, formatSeconds, githubLink, isActive, parseSteps, stepsText } from "../format";
import { useIntent } from "../keyboard/useIntent";
import { useProject } from "../project";

function RunJobPanel({ projects, jobs, onClose }: { projects: Project[]; jobs: Job[]; onClose: () => void }) {
  const navigate = useNavigate();
  const envs = projects.flatMap((p) => p.environments.map((e) => ({ ...e, projectName: p.name })));
  // "job:<id>" runs a saved job; "env:<id>" runs the commands typed below in that environment.
  const [target, setTarget] = useState(jobs[0] ? `job:${jobs[0].id}` : envs[0] ? `env:${envs[0].id}` : "");
  const [steps, setSteps] = useState("build");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const job = target.startsWith("job:") ? jobs.find((j) => `job:${j.id}` === target) : undefined;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const run = job ? await api.runJob(job.id) : await api.triggerRun(target.slice(4), parseSteps(steps));
      navigate(`/runs/${run.id}`);
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  if (envs.length === 0) {
    return (
      <section className="panel" aria-label="Run">
        <p>
          No environments yet. <Link to="/projects">Create a project and an environment</Link> first.
        </p>
      </section>
    );
  }
  return (
    <form className="panel form-grid" onSubmit={submit} aria-label="Run">
      <Field label="What to run">
        <select value={target} onChange={(e) => setTarget(e.target.value)}>
          {jobs.length > 0 && (
            <optgroup label="Saved jobs">
              {jobs.map((j) => (
                <option key={j.id} value={`job:${j.id}`}>
                  {j.name} ({j.project_name} / {j.environment_name})
                </option>
              ))}
            </optgroup>
          )}
          <optgroup label="Custom commands in">
            {envs.map((e) => (
              <option key={e.id} value={`env:${e.id}`}>
                {e.projectName} / {e.name} ({e.git_branch})
              </option>
            ))}
          </optgroup>
        </select>
      </Field>
      {job ? (
        <div className="field">
          <span className="field__label">Steps</span>
          <p className="mono steps-preview">{stepsText(job.steps)}</p>
        </div>
      ) : (
        <div className="field form-grid__wide">
          <label className="field__label" htmlFor="run-steps">
            dbt commands
          </label>
          <textarea
            id="run-steps"
            className="mono"
            rows={2}
            value={steps}
            onChange={(e) => setSteps(e.target.value)}
            required
            aria-describedby="run-steps-hint"
          />
          <span className="field__hint" id="run-steps-hint">
            One per line, run in order, e.g. <code>build --select tag:daily</code>
          </span>
        </div>
      )}
      <div className="form-actions form-grid__wide">
        <button className="btn btn--primary" type="submit" disabled={busy}>
          <Play size={14} aria-hidden="true" />
          Start run
        </button>
        <button className="btn btn--ghost" type="button" onClick={onClose}>
          <X size={14} aria-hidden="true" />
          Close
        </button>
      </div>
      <div className="form-grid__wide">
        <ErrorBanner error={error} />
      </div>
    </form>
  );
}

export function RunsPage() {
  const [open, setOpen] = useState(false);
  useIntent((intent) => intent.open && setOpen(true));
  const { projects: allProjects, projectId, project } = useProject();
  const runs = useLoad(
    () => api.runs(`?limit=100${projectId ? `&project_id=${projectId}` : ""}`),
    [projectId],
    3000,
    true,
  );
  const jobs = useLoad(() => api.jobs(projectId), [projectId]);
  const projects = { data: allProjects && project ? [project] : allProjects };
  const list = runs.data ?? [];

  const kpis = useMemo(() => {
    const day = list.filter((r) => Date.now() - Date.parse(r.created_at) < 86_400_000);
    const done = day.filter((r) => r.status === "success" || r.status === "failed");
    const ok = done.filter((r) => r.status === "success").length;
    const secs = day
      .filter((r) => r.started_at && r.finished_at)
      .map((r) => (Date.parse(r.finished_at!) - Date.parse(r.started_at!)) / 1000)
      .sort((a, b) => a - b);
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
        <Can role="developer">
          <button className="btn btn--primary" type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
            <Play size={14} aria-hidden="true" />
            New run
          </button>
        </Can>
      </PageHeader>
      {open && projects.data && jobs.data && (
        <RunJobPanel projects={projects.data} jobs={jobs.data} onClose={() => setOpen(false)} />
      )}
      <ErrorBanner error={runs.error} onRetry={runs.reload} />
      {runs.data && (
        <section className="kpis" aria-label="Last 24 hours">
          <div className="kpi">
            <span>Runs, last 24h</span>
            <strong>{kpis.count}</strong>
          </div>
          <div className="kpi">
            <span>Success rate</span>
            <strong>{kpis.rate}</strong>
          </div>
          <div className="kpi">
            <span>Median duration</span>
            <strong>{kpis.median}</strong>
          </div>
          <div className="kpi">
            <span>Active now</span>
            <strong>{kpis.active}</strong>
          </div>
        </section>
      )}
      {runs.loading ? (
        <Loading what="runs" />
      ) : !runs.data ? null : list.length === 0 ? (
        <Empty
          icon={LayoutList}
          title={project ? `No runs in ${project.name} yet` : "No runs yet"}
          action={
            <Can role="developer">
              {allProjects?.length === 0 ? (
                <Link className="btn btn--secondary" to="/projects">
                  Add a project first
                </Link>
              ) : (
                <button className="btn btn--primary" type="button" onClick={() => setOpen(true)}>
                  <Play size={14} aria-hidden="true" />
                  New run
                </button>
              )}
            </Can>
          }
        >
          Start one here, from a job&apos;s schedule or pull requests, or from CI through the API.
        </Empty>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>Run</th>
              <th>Project / environment</th>
              <th>Job / steps</th>
              <th>Status</th>
              <th>Trigger</th>
              <th>Commit</th>
              <th>Duration</th>
              <th>Started</th>
            </tr>
          </thead>
          <tbody>
            {list.map((r) => (
              <tr key={r.id}>
                <td className="mono">
                  <Link to={`/runs/${r.id}`}>{r.id}</Link>
                </td>
                <td>
                  {r.project_name} <span className="muted">/ {r.environment_name}</span>
                </td>
                <td>
                  {r.job_name && <span className="pill">{r.job_name}</span>}{" "}
                  <span className="mono">{stepsText(r.steps)}</span>
                </td>
                <td>
                  <StatusBadge status={r.status} />
                </td>
                <td className="nowrap">
                  {TRIGGER_LABEL[r.trigger] ?? r.trigger}
                  {r.created_by && <div className="muted small">{r.created_by}</div>}
                </td>
                <td className="mono nowrap" title={r.git_sha ?? undefined}>
                  {r.git_sha ? r.git_sha.slice(0, 7) : "—"}{" "}
                  {r.pull_request ? (
                    <a
                      className="plain-link pr-link"
                      href={githubLink(r) ?? undefined}
                      target="_blank"
                      rel="noreferrer"
                    >
                      <GitPullRequest size={12} aria-hidden="true" />#{r.pull_request}
                    </a>
                  ) : (
                    <span className="muted truncate">{r.git_branch}</span>
                  )}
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
