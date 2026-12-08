import { CalendarClock, Pencil, Play, Plus, Trash2, X } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, type Job, type JobInput, type Project } from "../api";
import { StatusBadge } from "../components/StatusBadge";
import { Empty, ErrorBanner, Field, PageHeader, useLoad } from "../components/ui";
import {
  SCHEDULE_PRESETS, ago, browserTimeZone, describeCron, parseSteps, stepsText, stepsToText, until,
} from "../format";

const CUSTOM = "custom";

function JobForm({ projects, job, onDone, onCancel }: {
  projects: Project[]; job: Job | null; onDone: () => void; onCancel: () => void;
}) {
  const envs = projects.flatMap((p) => p.environments.map((e) => ({ ...e, projectName: p.name })));
  const [name, setName] = useState(job?.name ?? "");
  const [envId, setEnvId] = useState(job?.environment_id ?? envs[0]?.id ?? "");
  const [steps, setSteps] = useState(job ? stepsToText(job.steps) : "build");
  const [cron, setCron] = useState(job?.schedule_cron ?? "");
  const [preset, setPreset] = useState(
    !job?.schedule_cron ? "" : SCHEDULE_PRESETS.some((p) => p.cron === job.schedule_cron) ? job.schedule_cron : CUSTOM,
  );
  const [timezone, setTimezone] = useState(job?.schedule_timezone ?? browserTimeZone());
  const [enabled, setEnabled] = useState(job?.schedule_enabled ?? false);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  if (envs.length === 0) {
    return (
      <section className="panel" aria-label="New job">
        <p>No environments yet. <Link to="/projects">Create a project and an environment</Link> first.</p>
      </section>
    );
  }

  function pickPreset(value: string) {
    setPreset(value);
    if (value === "") { setCron(""); setEnabled(false); }
    else if (value !== CUSTOM) { setCron(value); setEnabled(true); }
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    const body: JobInput = {
      name, environment_id: envId, steps: parseSteps(steps),
      schedule_cron: cron.trim() || null, schedule_timezone: timezone, schedule_enabled: enabled && !!cron.trim(),
    };
    try {
      if (job) await api.updateJob(job.id, { ...body, schedule_cron: body.schedule_cron ?? "" });
      else await api.createJob(body);
      onDone();
    } catch (err) { setError(err); setBusy(false); }
  }

  const sameProject = job ? envs.filter((e) => e.project_id === job.project_id) : envs;
  return (
    <form className="panel form-grid" onSubmit={submit} aria-label={job ? `Edit job ${job.name}` : "New job"}>
      <Field label="Name" hint="Lowercase, e.g. nightly-build">
        <input value={name} onChange={(e) => setName(e.target.value)} required />
      </Field>
      <Field label="Environment" hint="Branch, connection and schema come from here">
        <select value={envId} onChange={(e) => setEnvId(e.target.value)}>
          {sameProject.map((e) => <option key={e.id} value={e.id}>{e.projectName} / {e.name} ({e.git_branch})</option>)}
        </select>
      </Field>
      <div className="field form-grid__wide">
        <label className="field__label" htmlFor="job-steps">Steps</label>
        <textarea id="job-steps" className="mono" rows={3} value={steps} onChange={(e) => setSteps(e.target.value)} required
          aria-describedby="job-steps-hint" />
        <span className="field__hint" id="job-steps-hint">
          One dbt command per line, run in order; the run stops at the first failure. <code>dbt deps</code> runs first automatically when the project has packages.
        </span>
      </div>
      <Field label="Schedule">
        <select value={preset} onChange={(e) => pickPreset(e.target.value)}>
          <option value="">No schedule (run manually or via API)</option>
          {SCHEDULE_PRESETS.map((p) => <option key={p.cron} value={p.cron}>{p.label}</option>)}
          <option value={CUSTOM}>Custom cron…</option>
        </select>
      </Field>
      {preset === CUSTOM && (
        <Field label="Cron expression" hint="minute hour day month weekday, e.g. 30 2 * * *">
          <input className="mono" value={cron} onChange={(e) => setCron(e.target.value)} required />
        </Field>
      )}
      {preset !== "" && (
        <>
          <Field label="Time zone" hint="IANA name, e.g. Asia/Ho_Chi_Minh">
            <input className="mono" value={timezone} onChange={(e) => setTimezone(e.target.value)} required />
          </Field>
          <label className="check">
            <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />Schedule on
          </label>
        </>
      )}
      <div className="form-actions form-grid__wide">
        <button className="btn btn--primary" type="submit" disabled={busy}>{job ? "Save job" : "Create job"}</button>
        <button className="btn btn--ghost" type="button" onClick={onCancel}><X size={14} aria-hidden="true" />Cancel</button>
      </div>
      <div className="form-grid__wide"><ErrorBanner error={error} /></div>
    </form>
  );
}

function Schedule({ job }: { job: Job }) {
  if (!job.schedule_cron) return <span className="muted">Manual</span>;
  return (
    <div>
      <div>{describeCron(job.schedule_cron)}{job.schedule_timezone !== "UTC" && <span className="muted"> · {job.schedule_timezone}</span>}</div>
      <div className="muted small">
        {job.schedule_enabled && job.next_run_at ? <>Next {until(job.next_run_at)}</> : "Paused"}
      </div>
    </div>
  );
}

export function JobsPage() {
  const navigate = useNavigate();
  const jobs = useLoad(() => api.jobs(), [], 10000, true);
  const projects = useLoad(() => api.projects());
  const [editing, setEditing] = useState<Job | "new" | null>(null);
  const [error, setError] = useState<unknown>(null);
  const act = (p: Promise<unknown>) => p.then(() => { setError(null); void jobs.reload(); }, setError);

  async function runNow(job: Job) {
    try { navigate(`/runs/${(await api.runJob(job.id)).id}`); } catch (err) { setError(err); }
  }

  const done = () => { setEditing(null); void jobs.reload(); };
  return (
    <>
      <PageHeader title="Jobs">
        <button className="btn btn--primary" type="button" onClick={() => setEditing(editing ? null : "new")} aria-expanded={editing === "new"}>
          <Plus size={14} aria-hidden="true" />New job
        </button>
      </PageHeader>
      <p className="lead">
        A job is a saved list of dbt commands for one environment. Run it now, on a schedule, or from CI with{" "}
        <code>POST /api/v1/runs {"{"}"project": …, "job": …{"}"}</code>.
      </p>
      {editing && projects.data && (
        <JobForm projects={projects.data} job={editing === "new" ? null : editing} onDone={done} onCancel={() => setEditing(null)} />
      )}
      <ErrorBanner error={jobs.error ?? error} />
      {jobs.data?.length === 0 ? (
        <Empty>No jobs yet. Create one to run the same dbt commands again, or on a schedule.</Empty>
      ) : (
        <table className="table">
          <thead>
            <tr><th>Job</th><th>Project / environment</th><th>Steps</th><th>Schedule</th><th>Last run</th><th /></tr>
          </thead>
          <tbody>
            {jobs.data?.map((j) => (
              <tr key={j.id}>
                <td className="nowrap"><strong>{j.name}</strong></td>
                <td>{j.project_name} <span className="muted">/ {j.environment_name}</span></td>
                <td className="mono">{stepsText(j.steps)}</td>
                <td>
                  <div className="schedule-cell">
                    {j.schedule_cron && (
                      <label className="switch" title={j.schedule_enabled ? "Pause schedule" : "Turn schedule on"}>
                        <input type="checkbox" role="switch" checked={j.schedule_enabled}
                          aria-label={`Schedule for ${j.name}`}
                          onChange={(e) => act(api.updateJob(j.id, { schedule_enabled: e.target.checked }))} />
                        <span aria-hidden="true" />
                      </label>
                    )}
                    <Schedule job={j} />
                  </div>
                </td>
                <td className="nowrap">
                  {j.last_run ? (
                    <Link to={`/runs/${j.last_run.id}`} className="plain-link">
                      <StatusBadge status={j.last_run.status} /> <span className="muted small">{ago(j.last_run.created_at)}</span>
                    </Link>
                  ) : <span className="muted">Never</span>}
                </td>
                <td className="cell-actions nowrap">
                  <button className="btn btn--secondary" type="button" onClick={() => void runNow(j)}>
                    <Play size={14} aria-hidden="true" />Run now
                  </button>
                  <button className="btn btn--icon" type="button" aria-label={`Edit job ${j.name}`} onClick={() => setEditing(j)}>
                    <Pencil size={14} aria-hidden="true" />
                  </button>
                  <button className="btn btn--icon" type="button" aria-label={`Delete job ${j.name}`}
                    onClick={() => confirm(`Delete job ${j.name}? Its runs stay in the history.`) && act(api.deleteJob(j.id))}>
                    <Trash2 size={14} aria-hidden="true" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {jobs.data && jobs.data.some((j) => j.schedule_enabled) && (
        <p className="muted small footnote"><CalendarClock size={14} aria-hidden="true" />
          Schedules run in the API process. A tick is skipped if the job's previous run is still going, or if the API was down when it was due.
        </p>
      )}
    </>
  );
}
