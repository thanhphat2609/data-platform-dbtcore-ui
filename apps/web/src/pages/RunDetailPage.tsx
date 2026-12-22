import { Can } from "../auth";
import { ArrowLeft, SearchX, Square } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ApiError, type Run, type RunTask } from "../api";
import { followLogs } from "../logstream";
import { DagGraph } from "../components/DagGraph";
import { RunMeta } from "./runs/RunMeta";
import { RunResults } from "./runs/RunResults";
import { RunSteps } from "./runs/RunSteps";
import { StatusBadge } from "../components/StatusBadge";
import { Empty, ErrorBanner, Loading, PageHeader, useLoad } from "../components/ui";
import { isActive } from "../format";

/** Hover text of a task in the graph: its command, retries and error. */
function taskDetail(t: RunTask): string {
  const parts = [`dbt ${t.command.join(" ")}`];
  if (t.attempts > 1) parts.push(`${t.attempts} attempts`);
  if (t.error) parts.push(t.error);
  return parts.join(" · ");
}

function RunName({ run }: { run: Run }) {
  return (
    <>
      <StatusBadge status={run.status} />
      <span className="muted mono">{run.id}</span>
    </>
  );
}

export function RunDetailPage() {
  const { runId = "" } = useParams();
  const [lines, setLines] = useState<string[]>([]);
  const [streamError, setStreamError] = useState<unknown>(null);
  const [toggled, setToggled] = useState<Record<string, boolean>>({});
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
    setToggled({});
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

  const r = run.data;
  const missing = run.error instanceof ApiError && run.error.status === 404;
  /** From the graph: open the task's step and bring it into view. */
  const showTask = (key: string | null) => {
    if (!key) return;
    setToggled((t) => ({ ...t, [key]: true }));
    requestAnimationFrame(() => document.getElementById(`step-${key}`)?.scrollIntoView({ block: "nearest" }));
  };
  return (
    <>
      <Link className="back" to="/">
        <ArrowLeft size={14} aria-hidden="true" />
        All runs
      </Link>
      <PageHeader title={r?.job_name ?? "Run"} beside={r && <RunName run={r} />}>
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
      {r && <RunMeta run={r} />}
      {r && r.tasks.length > 1 && (
        <DagGraph
          label="Tasks of this run. Select one to open its log."
          selected={null}
          onSelect={showTask}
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
      {r && (
        <RunSteps
          run={r}
          lines={lines}
          toggled={toggled}
          onToggle={(key, open) => setToggled((t) => ({ ...t, [key]: open }))}
        />
      )}
    </>
  );
}
