import { Can } from "../auth";
import { CalendarClock, Pencil, Play, Plus, Trash2, Workflow } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, type Job } from "../api";
import { DagGraph } from "../components/DagGraph";
import { StatusBadge } from "../components/StatusBadge";
import { Empty, ErrorBanner, Loading, PageHeader, useLoad } from "../components/ui";
import { ago, stepsText } from "../format";
import { useIntent } from "../keyboard/useIntent";
import { useProject } from "../project";
import { JobForm } from "./jobs/JobForm";
import { Schedule, Triggers } from "./jobs/JobCells";

/** What a job runs: the command of a one-task job, else its tasks and how they connect. */
function TasksCell({ job }: { job: Job }) {
  if (job.tasks.length === 1) return <span className="mono">{stepsText(job.steps)}</span>;
  const chain = job.tasks.every((t, i) =>
    i === 0 ? !t.depends_on.length : t.depends_on.join() === job.tasks[i - 1].key,
  );
  return (
    <span title={stepsText(job.steps)}>
      {job.tasks.length} tasks{" "}
      <span className="muted small">{chain ? "in order" : `· up to ${job.max_parallel} at once`}</span>
    </span>
  );
}

/** Jobs that run after other jobs, as a graph with each job's last status. */
function JobLineage({ jobs }: { jobs: Job[] }) {
  const linked = new Set(jobs.flatMap((j) => (j.run_after.length ? [j.id, ...j.run_after] : [])));
  if (linked.size === 0) return null;
  const nodes = jobs
    .filter((j) => linked.has(j.id))
    .map((j) => ({ id: j.id, label: j.name, dependsOn: j.run_after, status: j.last_run?.status, detail: "Never run" }));
  return (
    <section aria-labelledby="job-lineage">
      <h2 className="section-title" id="job-lineage">
        <Workflow size={16} aria-hidden="true" /> Job dependencies
      </h2>
      <DagGraph nodes={nodes} label="Jobs and the jobs they run after" />
    </section>
  );
}

export function JobsPage() {
  const navigate = useNavigate();
  const { projects: allProjects, projectId, project, setProjectId } = useProject();
  const jobs = useLoad(() => api.jobs(projectId), [projectId], 10000, true);
  const projects = { data: allProjects && project ? [project] : allProjects };
  const [editing, setEditing] = useState<Job | "new" | null>(null);
  const [error, setError] = useState<unknown>(null);
  // From the command palette: a new job, or a job to edit (shown once the list holds it).
  const [editId, setEditId] = useState<string | null>(null);
  useIntent((intent) => (intent.open ? setEditing("new") : setEditId(intent.edit ?? null)));
  useEffect(() => {
    if (!editId || !jobs.data) return;
    const job = jobs.data.find((j) => j.id === editId);
    if (job) {
      setEditing(job);
      setEditId(null);
    } else if (projectId)
      setProjectId(""); // in another project: list them all
    else setEditId(null);
  }, [editId, jobs.data, projectId, setProjectId]);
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

  const names = new Map((jobs.data ?? []).map((j) => [j.id, j.name]));
  const done = () => {
    setEditing(null);
    void jobs.reload();
  };
  return (
    <>
      <PageHeader title="Jobs">
        <Can role="developer">
          <button
            className="btn btn--primary"
            type="button"
            onClick={() => setEditing(editing ? null : "new")}
            aria-expanded={editing === "new"}
          >
            <Plus size={14} aria-hidden="true" />
            New job
          </button>
        </Can>
      </PageHeader>
      <p className="lead">
        A job is a graph of dbt tasks for one environment. Run it now, on a schedule, on pull requests and merges, after
        other jobs, or from CI with{" "}
        <code>
          POST /api/v1/runs {"{"}"project": …, "job": …{"}"}
        </code>
        .
      </p>
      {editing && projects.data && (
        <JobForm
          projects={projects.data}
          jobs={jobs.data ?? []}
          job={editing === "new" ? null : editing}
          onDone={done}
          onCancel={() => setEditing(null)}
        />
      )}
      <ErrorBanner error={jobs.error ?? error} onRetry={jobs.error ? jobs.reload : undefined} />
      {jobs.data && <JobLineage jobs={jobs.data} />}
      {jobs.loading ? (
        <Loading what="jobs" />
      ) : !jobs.data ? null : jobs.data.length === 0 ? (
        <Empty
          icon={CalendarClock}
          title={project ? `No jobs in ${project.name} yet` : "No jobs yet"}
          action={
            <Can role="developer">
              <button className="btn btn--primary" type="button" onClick={() => setEditing("new")}>
                <Plus size={14} aria-hidden="true" />
                New job
              </button>
            </Can>
          }
        >
          A job saves dbt commands as tasks to run again: now, on a schedule, on pull requests or after other jobs.
        </Empty>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>Job</th>
              <th>Project / environment</th>
              <th>Tasks</th>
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
                <td>
                  <TasksCell job={j} />
                </td>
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
                  {j.run_after.length > 0 && (
                    <div className="muted small">
                      After {j.run_after.map((id) => names.get(id) ?? "a deleted job").join(", ")}
                    </div>
                  )}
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
                  <Can role="developer">
                    <button className="btn btn--secondary" type="button" onClick={() => void runNow(j)}>
                      <Play size={14} aria-hidden="true" />
                      Run now
                    </button>
                  </Can>
                  <Can role="developer">
                    <button
                      className="btn btn--icon"
                      type="button"
                      aria-label={`Edit job ${j.name}`}
                      onClick={() => setEditing(j)}
                    >
                      <Pencil size={14} aria-hidden="true" />
                    </button>
                  </Can>
                  <Can role="developer">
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
                  </Can>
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
