import { GitMerge, GitPullRequest } from "lucide-react";
import type { Job } from "../../api";
import { describeCron, until } from "../../format";

export function Triggers({ job }: { job: Job }) {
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

export function Schedule({ job }: { job: Job }) {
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
