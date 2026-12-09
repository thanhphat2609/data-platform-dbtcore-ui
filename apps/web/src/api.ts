// Typed client for the API. Signed-in browsers use a session cookie; scripts may store an API token.
import type { Lineage, NodeDetail, RunResult } from "./types-lineage";
export type * from "./types-lineage";
export type * from "./api-access";
export type RunStatus = "queued" | "running" | "success" | "failed" | "cancelled";

export type Trigger = "api" | "ui" | "schedule" | "pull_request" | "merge" | "dependency";
export type TaskStatus = "pending" | "running" | "success" | "failed" | "upstream_failed" | "cancelled";

/** One dbt command of a job, with the tasks it waits for (a DAG, like Airflow tasks). */
export interface TaskSpec {
  key: string;
  command: string[];
  depends_on: string[];
  retries: number;
  retry_delay_seconds: number;
}
export interface RunTask {
  key: string;
  command: string[];
  depends_on: string[];
  status: TaskStatus;
  attempts: number;
  retries: number;
  exit_code: number | null;
  error: string | null;
  started_at: string | null;
  finished_at: string | null;
}
export type GitAuth = "none" | "deploy_key" | "token" | "github_app";

export interface Run {
  id: string;
  status: RunStatus;
  project_id: string;
  project_name: string;
  environment_id: string;
  environment_name: string;
  job_id: string | null;
  job_name: string | null;
  command: string[];
  steps: string[][];
  tasks: RunTask[];
  max_parallel: number;
  trigger: Trigger;
  triggered_by_run_id: string | null;
  created_by: string | null; // the user or API token that started it
  git_branch: string;
  git_sha: string | null;
  exit_code: number | null;
  error: string | null;
  pull_request: number | null;
  target_schema: string;
  github_repo: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}
export interface Environment {
  id: string;
  project_id: string;
  name: string;
  git_branch: string;
  connection_id: string;
  connection_name: string;
  target_schema: string;
  threads: number;
}
export interface Project {
  id: string;
  name: string;
  git_url: string;
  subdir: string;
  created_at: string;
  environments: Environment[];
  git_auth: GitAuth;
  git_public_key: string | null;
  git_credentials_set: boolean;
  github_repo: string | null;
}
export interface ProjectInput {
  name: string;
  git_url: string;
  subdir: string;
  git_auth: GitAuth;
  git_token?: string;
  git_username?: string;
}
export interface ProjectPatch {
  git_url?: string;
  subdir?: string;
  git_auth?: GitAuth;
  git_token?: string;
  git_username?: string;
  regenerate_deploy_key?: boolean;
}
export interface AccessCheck {
  ok: boolean;
  message: string;
  default_branch: string | null;
  branches: string[];
  missing_branches: string[];
}
export interface GitHubStatus {
  configured: boolean;
  app_id: string | null;
  host: string;
  webhook_secret_set: boolean;
  webhook_url: string | null;
  public_url_set: boolean;
  app_name: string | null;
  app_url: string | null;
  error: string | null;
}
export interface AdapterField {
  name: string;
  label: string;
  type: "string" | "integer" | "secret";
  required: boolean;
  default: string | number | null;
  help: string;
}
export interface Adapter {
  type: string;
  label: string;
  fields: AdapterField[];
  schema_field: string;
}
export interface Connection {
  id: string;
  name: string;
  adapter: string;
  config: Record<string, string | number>;
  secrets_set: string[];
  created_at: string;
  updated_at: string;
}

export interface Job {
  id: string;
  name: string;
  project_id: string;
  project_name: string;
  environment_id: string;
  environment_name: string;
  steps: string[][];
  tasks: TaskSpec[];
  max_parallel: number;
  run_after: string[]; // ids of jobs that must succeed first
  schedule_cron: string | null;
  schedule_timezone: string;
  schedule_enabled: boolean;
  next_run_at: string | null;
  created_at: string;
  updated_at: string;
  run_on_pull_request: boolean;
  run_on_merge: boolean;
  git_branch: string;
  last_run: {
    id: string;
    status: RunStatus;
    created_at: string;
    started_at: string | null;
    finished_at: string | null;
  } | null;
}
export interface JobInput {
  name: string;
  environment_id: string;
  tasks: TaskSpec[];
  max_parallel: number;
  run_after: string[];
  schedule_cron: string | null;
  schedule_timezone: string;
  schedule_enabled: boolean;
  run_on_pull_request: boolean;
  run_on_merge: boolean;
}

const TOKEN_KEY = "dbtui.apiToken";
export const getToken = (): string => localStorage.getItem(TOKEN_KEY) ?? import.meta.env.VITE_DEV_API_TOKEN ?? "";
export const setToken = (token: string): void => localStorage.setItem(TOKEN_KEY, token);

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

/** Headers for every API call: the browser's session cookie goes along by itself (same origin). The
 * X-Requested-With header lets the API tell our UI from a cross-site form (CSRF). A stored API token
 * (development and scripts only) is sent as well. */
export function headers(json = false): Record<string, string> {
  const token = getToken();
  return {
    "X-Requested-With": "dbtui",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(json ? { "Content-Type": "application/json" } : {}),
  };
}

/** Fired when the API says the caller is not signed in, so the app can show the sign-in page. */
export const UNAUTHORIZED = "dbtui:unauthorized";

export async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api/v1${path}`, {
    method,
    headers: headers(body !== undefined),
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = typeof data.detail === "string" ? data.detail : (data.detail?.[0]?.msg ?? detail);
    } catch {
      /* not JSON */
    }
    if (res.status === 401 && !path.startsWith("/auth/")) window.dispatchEvent(new Event(UNAUTHORIZED));
    throw new ApiError(res.status, detail);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

export const api = {
  health: () => fetch("/api/v1/health").then((r) => r.ok),
  runs: (params = "") => request<Run[]>("GET", `/runs${params}`),
  run: (id: string) => request<Run>("GET", `/runs/${id}`),
  triggerRun: (environment_id: string, steps: string[][]) =>
    request<Run>("POST", "/runs", { environment_id, steps, trigger: "ui" }),
  runJob: (job_id: string) => request<Run>("POST", "/runs", { job_id, trigger: "ui" }),
  cancelRun: (id: string) => request<Run>("POST", `/runs/${id}/cancel`),
  projects: () => request<Project[]>("GET", "/projects"),
  createProject: (body: ProjectInput) => request<Project>("POST", "/projects", body),
  updateProject: (id: string, body: ProjectPatch) => request<Project>("PATCH", `/projects/${id}`, body),
  checkAccess: (id: string) => request<AccessCheck>("POST", `/projects/${id}/check-access`),
  github: (check = false) => request<GitHubStatus>("GET", `/github${check ? "?check=true" : ""}`),
  deleteProject: (id: string) => request<void>("DELETE", `/projects/${id}`),
  createEnvironment: (projectId: string, body: Omit<Environment, "id" | "project_id" | "connection_name">) =>
    request<Environment>("POST", `/projects/${projectId}/environments`, body),
  deleteEnvironment: (id: string) => request<void>("DELETE", `/environments/${id}`),
  adapters: () => request<Adapter[]>("GET", "/adapters"),
  connections: () => request<Connection[]>("GET", "/connections"),
  createConnection: (body: { name: string; adapter: string; values: Record<string, string> }) =>
    request<Connection>("POST", "/connections", body),
  updateConnection: (id: string, values: Record<string, string>) =>
    request<Connection>("PATCH", `/connections/${id}`, { values }),
  deleteConnection: (id: string) => request<void>("DELETE", `/connections/${id}`),
  jobs: (projectId = "") =>
    request<Job[]>("GET", `/jobs${projectId ? `?project_id=${encodeURIComponent(projectId)}` : ""}`),
  createJob: (body: JobInput) => request<Job>("POST", "/jobs", body),
  updateJob: (id: string, body: Partial<JobInput>) => request<Job>("PATCH", `/jobs/${id}`, body),
  deleteJob: (id: string) => request<void>("DELETE", `/jobs/${id}`),
  lineage: (envId: string) => request<Lineage>("GET", `/environments/${envId}/lineage`),
  lineageNode: (envId: string, id: string) =>
    request<NodeDetail>("GET", `/environments/${envId}/lineage/node?id=${encodeURIComponent(id)}`),
  runResults: (runId: string) =>
    request<{ run_id: string; available: boolean; results: RunResult[] }>("GET", `/runs/${runId}/results`),
};

/** Follow a run's log (Server-Sent Events over fetch, so the same headers as other calls are sent). */
export async function followLogs(
  runId: string,
  onLine: (line: string) => void,
  signal: AbortSignal,
): Promise<RunStatus | null> {
  const res = await fetch(`/api/v1/runs/${runId}/logs`, { headers: headers(), signal });
  if (!res.ok || !res.body) throw new ApiError(res.status, "Could not open the log stream");
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  let final: RunStatus | null = null;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let sep: number;
    while ((sep = buffer.indexOf("\n\n")) !== -1) {
      const event = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      const isEnd = event.startsWith("event: end");
      const data = event
        .split("\n")
        .find((l) => l.startsWith("data: "))
        ?.slice(6);
      if (data === undefined) continue;
      if (isEnd) final = (JSON.parse(data) as { status: RunStatus }).status;
      else onLine(JSON.parse(data) as string);
    }
  }
  return final;
}
