import { X } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, type Job, type JobInput, type Project } from "../../api";
import { ErrorBanner, Field } from "../../components/ui";
import { SCHEDULE_PRESETS, browserTimeZone } from "../../format";
import type { Outcome } from "../../api-notifications";
import { NotifyFields } from "./NotifyFields";
import { TaskEditor, fromDrafts, toDrafts, type TaskDraft } from "./TaskEditor";

const NEW_TASKS: TaskDraft[] = [
  { key: "build", command: "build", depends_on: [], retries: 0, retry_delay_seconds: 30 },
];
const CUSTOM = "custom";

export function JobForm({
  projects,
  jobs,
  job,
  onDone,
  onCancel,
}: {
  projects: Project[];
  jobs: Job[];
  job: Job | null;
  onDone: () => void;
  onCancel: () => void;
}) {
  const envs = projects.flatMap((p) => p.environments.map((e) => ({ ...e, projectName: p.name })));
  const [name, setName] = useState(job?.name ?? "");
  const [envId, setEnvId] = useState(job?.environment_id ?? envs[0]?.id ?? "");
  const [tasks, setTasks] = useState<TaskDraft[]>(job ? toDrafts(job.tasks) : NEW_TASKS);
  const [maxParallel, setMaxParallel] = useState(job?.max_parallel ?? 2);
  const [runAfter, setRunAfter] = useState<string[]>(job?.run_after ?? []);
  const [cron, setCron] = useState(job?.schedule_cron ?? "");
  const [preset, setPreset] = useState(
    !job?.schedule_cron ? "" : SCHEDULE_PRESETS.some((p) => p.cron === job.schedule_cron) ? job.schedule_cron : CUSTOM,
  );
  const [timezone, setTimezone] = useState(job?.schedule_timezone ?? browserTimeZone());
  const [enabled, setEnabled] = useState(job?.schedule_enabled ?? false);
  const [onPr, setOnPr] = useState(job?.run_on_pull_request ?? false);
  const [onMerge, setOnMerge] = useState(job?.run_on_merge ?? false);
  const [notifyOn, setNotifyOn] = useState<Outcome[]>(job?.notify_on ?? ["failed"]);
  const [channelIds, setChannelIds] = useState<string[]>(job?.notify_channel_ids ?? []);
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
      tasks: fromDrafts(tasks),
      max_parallel: maxParallel,
      run_after: runAfter,
      schedule_cron: cron.trim() || null,
      schedule_timezone: timezone,
      schedule_enabled: enabled && !!cron.trim(),
      run_on_pull_request: onPr,
      run_on_merge: onMerge,
      notify_on: notifyOn,
      notify_channel_ids: channelIds,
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
  const upstreamChoices = jobs.filter((j) => j.project_id === env?.project_id && j.id !== job?.id);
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
      <fieldset className="field form-grid__wide">
        <legend className="field__label">Tasks</legend>
        <span className="field__hint">
          Each task is one dbt command. A task starts when the tasks it runs after have succeeded; tasks that do not
          wait for each other run in parallel. If one fails, only the tasks after it are skipped.
          <br />
          <code>dbt deps</code> runs first automatically when the project has packages.
        </span>
        <TaskEditor tasks={tasks} onChange={setTasks} />
      </fieldset>
      <Field label="Parallel tasks" hint="How many tasks may run at the same time">
        <select value={maxParallel} onChange={(e) => setMaxParallel(Number(e.target.value))}>
          {[1, 2, 3, 4, 6, 8].map((n) => (
            <option key={n}>{n}</option>
          ))}
        </select>
      </Field>
      <fieldset className="field">
        <legend className="field__label">Run after jobs</legend>
        {upstreamChoices.length === 0 ? (
          <span className="field__hint">No other jobs in this project yet.</span>
        ) : (
          <div className="chips">
            {upstreamChoices.map((j) => (
              <label key={j.id} className="chip">
                <input
                  type="checkbox"
                  checked={runAfter.includes(j.id)}
                  onChange={() =>
                    setRunAfter(runAfter.includes(j.id) ? runAfter.filter((x) => x !== j.id) : [...runAfter, j.id])
                  }
                />
                {j.name}
              </label>
            ))}
          </div>
        )}
        <span className="field__hint">Starts once every job checked here has succeeded again.</span>
      </fieldset>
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
            ? "Needs the GitHub webhook (Settings → GitHub). " +
              "With the GitHub App, results also show as checks on the pull request."
            : "This project's repository is not on GitHub, so these triggers will not fire."}
        </span>
      </fieldset>
      <NotifyFields
        on={notifyOn}
        channelIds={channelIds}
        onChange={(on, ids) => {
          setNotifyOn(on);
          setChannelIds(ids);
        }}
      />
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
