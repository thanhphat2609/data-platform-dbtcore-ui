import { CalendarClock, GitMerge, GitPullRequest, Pencil, Play, Plus, Trash2, X } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, type Job, type JobInput, type Project } from "../api";
import { StatusBadge } from "../components/StatusBadge";
import { Empty, ErrorBanner, Field, PageHeader, useLoad } from "../components/ui";
import { useProject } from "../project";
import {
  SCHEDULE_PRESETS,
  ago,
  browserTimeZone,
  describeCron,
  parseSteps,
  stepsText,
  stepsToText,
  until,
} from "../format";

const CUSTOM = "custom";

function JobForm({
  projects,
  job,
  onDone,
  onCancel,
}: {
  projects: Project[];
  job: Job | null;
  onDone: () => void;
  onCancel: () => void;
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
  const [onPr, setOnPr] = useState(job?.run_on_pull_request ?? false);
  const [onMerge, setOnMerge] = useState(job?.run_on_merge ?? false);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  if (envs.length === 0) {
    return (
      <section className="panel" aria-label="New job">
        <p>
          No environments yet. <Link to="/projects">Create a project and an environment</Link> first.
        </p>
      </section>
    );
  }

  function pickPreset(value: string) {
    setPreset(value);
    if (value === "") {
      setCron("");
      setEnabled(false);
    } else if (value !== CUSTOM) {
      setCron(value);
      setEnabled(true);
    }
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    const body: JobInput = {
      name,
      environment_id: envId,
      steps: parseSteps(steps),
      schedule_cron: cron.trim() || null,
      schedule_timezone: timezone,
      schedule_enabled: enabled && !!cron.trim(),
      run_on_pull_request: onPr,
      run_on_merge: onMerge,
    };
    try {
      if (job) await api.updateJob(job.id, { ...body, schedule_cron: body.schedule_cron ?? "" });
      else await api.createJob(body);
      onDone();
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  const sameProject = job ? envs.filter((e) => e.project_id === job.project_id) : envs;
  const env = envs.find((e) => e.id === envId);
  const onGitHub = !!projects.find((p) => p.id === env?.project_id)?.github_repo;
  return (
    <form className="panel form-grid" onSubmit={submit} aria-label={job ? `Edit job ${job.name}` : "New job"}>
      <Field label="Name" hint="Lowercase, e.g. nightly-build">
        <input value={name} onChange={(e) => setName(e.target.value)} required />
      </Field>
      <Field label="Environment" hint="Branch, connection and schema come from here">
        <select value={envId} onChange={(e) => setEnvId(e.target.value)}>
          {sameProject.map((e) => (
            <option key={e.id} value={e.id}>
              {e.projectName} / {e.name} ({e.git_branch})
            </option>
          ))}
        </select>
      </Field>
      <div className="field form-grid__wide">
        <label className="field__label" htmlFor="job-steps">
          Steps
        </label>
        <textarea
          id="job-steps"
          className="mono"
          rows={3}
          value={steps}
          onChange={(e) => setSteps(e.target.value)}
          required
          aria-describedby="job-steps-hint"
        />
        <span className="field__hint" id="job-steps-hint">
          One dbt command per line, run in order; the run stops at the first failure. <code>dbt deps</code> runs first
          automatically when the project has packages.
        </span>
      </div>
      <Field label="Schedule">
        <select value={preset} onChange={(e) => pickPreset(e.target.value)}>
          <option value="">No schedule (run manually or via API)</option>
          {SCHEDULE_PRESETS.map((p) => (
            <option key={p.cron} value={p.cron}>
              {p.label}
            </option>
          ))}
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
            <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
            Schedule on
          </label>
        </>
      )}
      <fieldset className="field form-grid__wide triggers">
        <legend className="field__label">GitHub triggers</legend>
        <label className="check">
          <input type="checkbox" checked={onPr} onChange={(e) => setOnPr(e.target.checked)} />
          Run on pull requests into <code>{env?.git_branch ?? "the branch"}</code>, in a schema of their own
        </label>
        <label className="check">
          <input type="checkbox" checked={onMerge} onChange={(e) => setOnMerge(e.target.checked)} />
          Run on merges (pushes) to <code>{env?.git_branch ?? "the branch"}</code>
        </label>
        <span className="field__hint">
          {onGitHub
            ? "Needs the GitHub webhook (Settings → GitHub). With the GitHub App, results also show as checks on the pull request."
            : "This project's repository is not on GitHub, so these triggers will not fire."}
        </span>
      </fieldset>
      <div className="form-actions form-grid__wide">
        <button className="btn btn--primary" type="submit" disabled={busy}>
          {job ? "Save job" : "Create job"}
        </button>
        <button className="btn btn--ghost" type="button" onClick={onCancel}>
          <X size={14} aria-hidden="true" />
          Cancel
        </button>
      </div>
      <div className="form-grid__wide">
        <ErrorBanner error={error} />
      </div>
    </form>
  );
}

function Triggers({ job }: { job: Job }) {
  if (!job.run_on_pull_request && !job.run_on_merge) return null;
  return (
    <div className="trigger-tags">
      {job.run_on_pull_request && (
        <span className="pill" title={`Pull requests into ${job.git_branch}`}>
          <GitPullRequest size={12} aria-hidden="true" /> PRs
        </span>
      )}
      {job.run_on_merge && (
        <span className="pill" title={`Pushes to ${job.git_branch}`}>
          <GitMerge size={12} aria-hidden="true" /> Merges
        </span>
      )}
    </div>
  );
}

function Schedule({ job }: { job: Job }) {
  if (!job.schedule_cron)
    return <span className="muted">{job.run_on_pull_request || job.run_on_merge ? "No schedule" : "Manual"}</span>;
  return (
    <div>
      <div>
        {describeCron(job.schedule_cron)}
        {job.schedule_timezone !== "UTC" && <span className="muted"> · {job.schedule_timezone}</span>}
      </div>
      <div className="muted small">
        {job.schedule_enabled && job.next_run_at ? <>Next {until(job.next_run_at)}</> : "Paused"}
      </div>
    </div>
  );
}

export function JobsPage() {
  const navigate = useNavigate();
  const { projects: allProjects, projectId, project } = useProject();
  const jobs = useLoad(() => api.jobs(projectId), [projectId], 10000, true);
  const projects = { data: allProjects && project ? [project] : allProjects };
  const [editing, setEditing] = useState<Job | "new" | null>(null);
  const [error, setError] = useState<unknown>(null);
  const act = (p: Promise<unknown>) =>
    p.then(() => {
      setError(null);
      void jobs.reload();
    }, setError);

  async function runNow(job: Job) {
    try {
      navigate(`/runs/${(await api.runJob(job.id)).id}`);
    } catch (err) {
      setError(err);
    }
  }

  const done = () => {
    setEditing(null);
    void jobs.reload();
  };
  return (
    <>
      <PageHeader title="Jobs">
        <button
          className="btn btn--primary"
          type="button"
          onClick={() => setEditing(editing ? null : "new")}
          aria-expanded={editing === "new"}
        >
          <Plus size={14} aria-hidden="true" />
          New job
        </button>
      </PageHeader>
      <p className="lead">
        A job is a saved list of dbt commands for one environment. Run it now, on a schedule, on pull requests and
        merges, or from CI with{" "}
        <code>
          POST /api/v1/runs {"{"}"project": …, "job": …{"}"}
        </code>
        .
      </p>
      {editing && projects.data && (
        <JobForm
          projects={projects.data}
          job={editing === "new" ? null : editing}
          onDone={done}
          onCancel={() => setEditing(null)}
        />
      )}
      <ErrorBanner error={jobs.error ?? error} />
      {jobs.data?.length === 0 ? (
        <Empty>
          {project ? `No jobs in ${project.name} yet.` : "No jobs yet."} Create one to run the same dbt commands again,
          on a schedule, or on pull requests.
        </Empty>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>Job</th>
              <th>Project / environment</th>
              <th>Steps</th>
              <th>Triggers</th>
              <th>Last run</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {jobs.data?.map((j) => (
              <tr key={j.id}>
                <td className="nowrap">
                  <strong>{j.name}</strong>
                </td>
                <td>
                  {j.project_name} <span className="muted">/ {j.environment_name}</span>
                </td>
                <td className="mono">{stepsText(j.steps)}</td>
                <td>
                  <div className="schedule-cell">
                    {j.schedule_cron && (
                      <label className="switch" title={j.schedule_enabled ? "Pause schedule" : "Turn schedule on"}>
                        <input
                          type="checkbox"
                          role="switch"
                          checked={j.schedule_enabled}
                          aria-label={`Schedule for ${j.name}`}
                          onChange={(e) => act(api.updateJob(j.id, { schedule_enabled: e.target.checked }))}
                        />
                        <span aria-hidden="true" />
                      </label>
                    )}
                    <Schedule job={j} />
                  </div>
                  <Triggers job={j} />
                </td>
                <td className="nowrap">
                  {j.last_run ? (
                    <Link to={`/runs/${j.last_run.id}`} className="plain-link">
                      <StatusBadge status={j.last_run.status} />{" "}
                      <span className="muted small">{ago(j.last_run.created_at)}</span>
                    </Link>
                  ) : (
                    <span className="muted">Never</span>
                  )}
                </td>
                <td className="cell-actions nowrap">
                  <button className="btn btn--secondary" type="button" onClick={() => void runNow(j)}>
                    <Play size={14} aria-hidden="true" />
                    Run now
                  </button>
                  <button
                    className="btn btn--icon"
                    type="button"
                    aria-label={`Edit job ${j.name}`}
                    onClick={() => setEditing(j)}
                  >
                    <Pencil size={14} aria-hidden="true" />
                  </button>
                  <button
                    className="btn btn--icon"
                    type="button"
                    aria-label={`Delete job ${j.name}`}
                    onClick={() =>
                      confirm(`Delete job ${j.name}? Its runs stay in the history.`) && act(api.deleteJob(j.id))
                    }
                  >
                    <Trash2 size={14} aria-hidden="true" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {jobs.data && jobs.data.some((j) => j.schedule_enabled) && (
        <p className="muted small footnote">
          <CalendarClock size={14} aria-hidden="true" />
          Schedules run in the API process. A tick is skipped if the job's previous run is still going, or if the API
          was down when it was due.
        </p>
      )}
    </>
  );
}
