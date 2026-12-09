import type { Run } from "./api";

export function formatSeconds(total: number): string {
  const s = Math.max(0, Math.round(total));
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`;
}

export function duration(run: Pick<Run, "started_at" | "finished_at">, now = Date.now()): string {
  if (!run.started_at) return "—";
  const end = run.finished_at ? Date.parse(run.finished_at) : now;
  return formatSeconds((end - Date.parse(run.started_at)) / 1000);
}

export function ago(iso: string, now = Date.now()): string {
  const s = Math.round((now - Date.parse(iso)) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return new Date(iso).toLocaleDateString();
}

/** Time until a future moment, e.g. "in 3 h". */
export function until(iso: string, now = Date.now()): string {
  const s = Math.round((Date.parse(iso) - now) / 1000);
  if (s < 60) return "in < 1 min";
  if (s < 3600) return `in ${Math.floor(s / 60)} min`;
  if (s < 86400) return `in ${Math.floor(s / 3600)} h`;
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

/** "dbt seed → dbt build -s x" */
export const stepsText = (steps: string[][]) => steps.map((s) => `dbt ${s.join(" ")}`).join(" → ");

/** One dbt command per line; a leading "dbt" is optional. Quotes group words: --vars '{"a": 1}'. */
export function parseSteps(text: string): string[][] {
  return text
    .split("\n")
    .map((line) => {
      const words = [...line.matchAll(/"([^"]*)"|'([^']*)'|(\S+)/g)].map((m) => m[1] ?? m[2] ?? m[3]);
      return words[0] === "dbt" ? words.slice(1) : words;
    })
    .filter((words) => words.length > 0);
}

export const stepsToText = (steps: string[][]) =>
  steps.map((s) => s.map((w) => (/[\s"']/.test(w) ? `'${w}'` : w)).join(" ")).join("\n");

export const SCHEDULE_PRESETS: { label: string; cron: string }[] = [
  { label: "Every 15 minutes", cron: "*/15 * * * *" },
  { label: "Every hour", cron: "0 * * * *" },
  { label: "Every day at 06:00", cron: "0 6 * * *" },
  { label: "Weekdays at 06:00", cron: "0 6 * * 1-5" },
  { label: "Mondays at 06:00", cron: "0 6 * * 1" },
];

export function describeCron(cron: string): string {
  return SCHEDULE_PRESETS.find((p) => p.cron === cron)?.label ?? cron;
}

export const browserTimeZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

export const isActive = (r: Pick<Run, "status">) => r.status === "queued" || r.status === "running";

export const TRIGGER_LABEL: Record<string, string> = {
  ui: "UI",
  api: "API",
  schedule: "Schedule",
  pull_request: "Pull request",
  merge: "Merge",
  dependency: "Upstream job",
};

export const GIT_AUTH_LABEL: Record<string, string> = {
  none: "Public",
  deploy_key: "Deploy key",
  token: "Access token",
  github_app: "GitHub App",
};

/** Link to a run's pull request or commit on GitHub, when it came from there. */
export function githubLink(
  run: { github_repo: string | null; pull_request: number | null; git_sha: string | null },
  host = "github.com",
): string | null {
  if (!run.github_repo) return null;
  if (run.pull_request) return `https://${host}/${run.github_repo}/pull/${run.pull_request}`;
  return run.git_sha ? `https://${host}/${run.github_repo}/commit/${run.git_sha}` : null;
}
