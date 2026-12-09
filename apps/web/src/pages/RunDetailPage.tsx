import { Can } from "../auth";
import { ArrowLeft, SearchX, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ApiError, type RunTask } from "../api";
import { followLogs } from "../logstream";
import { AnsiLine } from "../components/AnsiLine";
import { DagGraph } from "../components/DagGraph";
import { RunResults } from "./runs/RunResults";
import { StatusBadge } from "../components/StatusBadge";
import { Empty, ErrorBanner, Loading, PageHeader, useLoad } from "../components/ui";
import { TRIGGER_LABEL, duration, githubLink, isActive, stepsText } from "../format";

/** Hover text of a task in the graph: its command, retries and error. */
function taskDetail(t: RunTask): string {
  const parts = [`dbt ${t.command.join(" ")}`];
  if (t.attempts > 1) parts.push(`${t.attempts} attempts`);
  if (t.error) parts.push(t.error);
  return parts.join(" · ");
}

export function RunDetailPage() {
  const { runId = "" } = useParams();
  const [lines, setLines] = useState<string[]>([]);
  const [streamError, setStreamError] = useState<unknown>(null);
  const [follow, setFollow] = useState(true);
  const [task, setTask] = useState<string | null>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState(true);
  // Refresh the header (status, duration) every 2s while the run is active.
  const run = useLoad(
    () =>
      api.run(runId).then((r) => {
        setActive(isActive(r));
        return r;
      }),
    [runId],
    2000,
    active,
  );

  useEffect(() => {
    const ctrl = new AbortController();
    setLines([]);
    const buffer: string[] = [];
    let raf = 0;
    // Take the batch outside the updater: updaters must be pure (StrictMode calls them twice).
    const flush = () => {
      raf = 0;
      const batch = buffer.splice(0);
      if (batch.length) setLines((prev) => prev.concat(batch));
    };
    followLogs(
      runId,
      (line) => {
        buffer.push(line);
        if (!raf) raf = requestAnimationFrame(flush);
      },
      ctrl.signal,
    )
      .then(() => {
        flush();
        void run.reload();
      })
      .catch((err) => {
        if (!ctrl.signal.aborted) setStreamError(err);
      });
    return () => {
      ctrl.abort();
      cancelAnimationFrame(raf);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId]);

  useEffect(() => {
    if (follow && logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [lines, follow]);

  const r = run.data;
  const missing = run.error instanceof ApiError && run.error.status === 404;
  const prefix = task ? `[${task}] ` : "";
  const shown = prefix ? lines.filter((l) => l.startsWith(prefix)).map((l) => l.slice(prefix.length)) : lines;
  return (
    <>
      <Link className="back" to="/">
        <ArrowLeft size={14} aria-hidden="true" />
        All runs
      </Link>
      <PageHeader title={`Run ${runId}`}>
        {r && isActive(r) && (
          <Can role="developer">
            <button
              className="btn btn--danger"
              type="button"
              onClick={() => api.cancelRun(runId).then(run.reload, run.reload)}
            >
              <Square size={14} aria-hidden="true" />
              Cancel
            </button>
          </Can>
        )}
      </PageHeader>
      {missing ? (
        <Empty
          icon={SearchX}
          title="This run does not exist"
          action={
            <Link className="btn btn--secondary" to="/">
              All runs
            </Link>
          }
        >
          It may have been deleted with its project, or the link is mistyped.
        </Empty>
      ) : (
        <ErrorBanner error={run.error} onRetry={run.reload} />
      )}
      {!missing && <ErrorBanner error={streamError} />}
      {run.loading && <Loading what="the run" />}
      {r && (
        <dl className="meta">
          <div>
            <dt>Status</dt>
            <dd>
              <StatusBadge status={r.status} />
            </dd>
          </div>
          <div>
            <dt>Project / environment</dt>
            <dd>
              {r.project_name} / {r.environment_name}
            </dd>
          </div>
          <div>
            <dt>{r.job_name ? "Job" : r.tasks.length > 1 ? "Tasks" : "Command"}</dt>
            <dd>
              {r.job_name && <span className="pill">{r.job_name}</span>}
              {r.job_name && " "}
              {r.tasks.length > 1 ? (
                <span title={stepsText(r.steps)}>
                  {r.tasks.length} tasks, up to {r.max_parallel} at once
                </span>
              ) : (
                <span className="mono">{stepsText(r.steps)}</span>
              )}
            </dd>
          </div>
          <div>
            <dt>Commit</dt>
            <dd className="mono">
              {r.pull_request ? `PR #${r.pull_request} → ${r.git_branch}` : r.git_branch}
              {r.git_sha ? ` @ ${r.git_sha.slice(0, 12)}` : ""}
              {githubLink(r) && (
                <>
                  {" "}
                  ·{" "}
                  <a href={githubLink(r)!} target="_blank" rel="noreferrer">
                    GitHub
                  </a>
                </>
              )}
            </dd>
          </div>
          <div>
            <dt>Schema</dt>
            <dd className="mono">{r.target_schema}</dd>
          </div>
          <div>
            <dt>Duration</dt>
            <dd className="mono">{duration(r)}</dd>
          </div>
          <div>
            <dt>Triggered by</dt>
            <dd>
              {TRIGGER_LABEL[r.trigger] ?? r.trigger}
              {r.created_by && <> · {r.created_by}</>}
              {r.triggered_by_run_id && (
                <>
                  {" "}
                  · <Link to={`/runs/${r.triggered_by_run_id}`}>run {r.triggered_by_run_id}</Link>
                </>
              )}
            </dd>
          </div>
          {r.error && (
            <div className="meta__wide">
              <dt>Error</dt>
              <dd>{r.error}</dd>
            </div>
          )}
        </dl>
      )}
      {r && r.tasks.length > 1 && (
        <DagGraph
          label="Tasks of this run. Select one to show only its output."
          selected={task}
          onSelect={setTask}
          nodes={r.tasks.map((t) => ({
            id: t.key,
            label: t.key,
            status: t.status,
            dependsOn: t.depends_on,
            detail: taskDetail(t),
          }))}
        />
      )}
      {r && !isActive(r) && <RunResults runId={runId} tasks={r.tasks.length > 1} />}
      <div className="log-toolbar">
        <span className="log-toolbar__info">
          <span className="muted">
            {shown.length} lines
            {task && (
              <>
                {" "}
                of task <code>{task}</code>
              </>
            )}
          </span>
          {task && (
            <button className="btn btn--ghost" type="button" onClick={() => setTask(null)}>
              Show all tasks
            </button>
          )}
        </span>
        <label className="check">
          <input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} />
          Follow output
        </label>
      </div>
      <div className="log" ref={logRef} role="log" aria-live="off" tabIndex={0}>
        {shown.map((l, i) => (
          <AnsiLine key={i} text={l} />
        ))}
      </div>
    </>
  );
}
