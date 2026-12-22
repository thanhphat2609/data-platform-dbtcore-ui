// A run's log, split into its steps. Pure: no React.
import type { Run, TaskStatus } from "../../api";
import { duration, isActive } from "../../format";

export interface Step {
  key: string;
  title: string;
  status: TaskStatus;
  time: string;
  lines: string[];
  note?: string; // retries or the error
}

export const PREPARE = " prepare"; // starts with a space, so it is no task's key

/** "Prepare" (everything before the first dbt command), then one step per task. With several tasks the API puts
 * `[key] ` before each task's line; with one task its lines follow the "[dbtui] dbt …" line that starts it. */
export function stepsOf(run: Run, lines: string[]): Step[] {
  const many = run.tasks.length > 1;
  const prefixes = run.tasks.map((t) => `[${t.key}] `);
  const isStart = (l: string) => (many ? prefixes.some((p) => l.startsWith(p)) : l.startsWith("[dbtui] dbt "));
  const found = lines.findIndex(isStart);
  const start = found === -1 ? lines.length : found;
  const first = run.tasks
    .map((t) => t.started_at)
    .filter((t): t is string => t !== null)
    .sort()[0];
  const prepared: TaskStatus = first
    ? "success"
    : run.status === "queued"
      ? "pending"
      : run.status === "success" // no task times, but it did run
        ? "success"
        : run.status;
  return [
    {
      key: PREPARE,
      title: "Get the code",
      status: prepared,
      time: run.started_at ? duration({ started_at: run.started_at, finished_at: first ?? run.finished_at }) : "",
      lines: lines.slice(0, start),
    },
    ...run.tasks.map((t, i) => ({
      key: t.key,
      title: `dbt ${t.command.join(" ")}`,
      status: t.status,
      time: t.started_at ? duration(t) : "",
      lines: many
        ? lines.filter((l) => l.startsWith(prefixes[i])).map((l) => l.slice(prefixes[i].length))
        : lines.slice(start),
      note: [t.attempts > 1 && `${t.attempts} attempts`, t.error].filter(Boolean).join(" · ") || undefined,
    })),
  ];
}

/** Open without a click: what runs now, what failed, and the only task of a run. */
export function opensItself(run: Run, step: Step): boolean {
  if (step.status === "failed" || (step.status === "running" && isActive(run))) return true;
  return run.tasks.length === 1 && step.key !== PREPARE && step.lines.length > 0;
}
