// What a run was: its environment, commit, schema, duration and what started it.
import { Link } from "react-router-dom";
import type { Run } from "../../api";
import { TRIGGER_LABEL, duration, githubLink, stepsText } from "../../format";

export function RunMeta({ run: r }: { run: Run }) {
  return (
    <dl className="meta">
      <div>
        <dt>Project / environment</dt>
        <dd>
          {r.project_name} / {r.environment_name}
        </dd>
      </div>
      <div>
        <dt>{r.job_name ? "Job" : r.tasks.length > 1 ? "Tasks" : "Command"}</dt>
        <dd>
          {r.job_name && <>{r.job_name} · </>}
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
  );
}
