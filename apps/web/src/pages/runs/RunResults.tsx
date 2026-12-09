import { useState } from "react";
import { api, type RunResult } from "../../api";
import { ResultBadge, resultTone } from "../../components/ResultBadge";
import { ErrorBanner, useLoad } from "../../components/ui";

const ORDER = { failed: 0, warned: 1, skipped: 2, success: 3, none: 4 };

function summary(results: RunResult[]): string {
  const count = (tone: string) => results.filter((r) => resultTone(r.status) === tone).length;
  const parts = [`${results.length} results`, `${count("success")} ok`];
  if (count("failed")) parts.push(`${count("failed")} failed`);
  if (count("warned")) parts.push(`${count("warned")} warnings`);
  if (count("skipped")) parts.push(`${count("skipped")} skipped`);
  return parts.join(" · ");
}

/** What each model, seed, snapshot and test did in a finished run, from its run_results.json. */
export function RunResults({ runId, tasks }: { runId: string; tasks: boolean }) {
  const data = useLoad(() => api.runResults(runId), [runId]);
  const [problems, setProblems] = useState(false);
  if (!data.data?.available) return <ErrorBanner error={data.error} />;
  const all = data.data.results;
  const bad = all.filter((r) => ["failed", "warned"].includes(resultTone(r.status)));
  const rows = (problems ? bad : all)
    .slice()
    .sort((a, b) => ORDER[resultTone(a.status)] - ORDER[resultTone(b.status)] || b.execution_time - a.execution_time);
  return (
    <details className="results" open={bad.length > 0}>
      <summary>
        <strong>Results</strong> <span className="muted">{summary(all)}</span>
      </summary>
      <label className="check">
        <input type="checkbox" checked={problems} onChange={(e) => setProblems(e.target.checked)} />
        Only failures and warnings
      </label>
      <table className="table table--compact">
        <thead>
          <tr>
            <th>Node</th>
            <th>Type</th>
            {tasks && <th>Task</th>}
            <th>Status</th>
            <th className="num">Time</th>
            <th>Message</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={`${r.task}-${r.unique_id}-${i}`}>
              <td className="mono">{r.name}</td>
              <td className="muted">{r.resource_type}</td>
              {tasks && <td className="mono muted">{r.task}</td>}
              <td>
                <ResultBadge status={r.status} />
              </td>
              <td className="num mono">{r.execution_time.toFixed(2)}s</td>
              <td className="small">
                {r.failures ? `${r.failures} failing rows. ` : ""}
                {r.message}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}
