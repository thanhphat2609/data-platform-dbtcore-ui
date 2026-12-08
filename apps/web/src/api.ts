// Typed client for the API. The token lives in localStorage (set on the Settings page).
export type RunStatus = "queued" | "running" | "success" | "failed" | "cancelled";

export interface Run {
  id: string; status: RunStatus; project_id: string; project_name: string;
  environment_id: string; environment_name: string; job_id: string | null; job_name: string | null;
  command: string[]; steps: string[][]; trigger: "api" | "ui" | "schedule";
  git_branch: string; git_sha: string | null; exit_code: number | null; error: string | null;
  created_at: string; started_at: string | null; finished_at: string | null;
}
export interface Environment {
  id: string; project_id: string; name: string; git_branch: string; connection_id: string;
  connection_name: string; target_schema: string; threads: number;
}
export interface Project { id: string; name: string; git_url: string; subdir: string; created_at: string; environments: Environment[] }
export interface AdapterField { name: string; label: string; type: "string" | "integer" | "secret"; required: boolean; default: string | number | null; help: string }
export interface Adapter { type: string; label: string; fields: AdapterField[]; schema_field: string }
export interface Connection {
  id: string; name: string; adapter: string; config: Record<string, string | number>;
  secrets_set: string[]; created_at: string; updated_at: string;
}

export interface Job {
  id: string; name: string; project_id: string; project_name: string; environment_id: string; environment_name: string;
  steps: string[][]; schedule_cron: string | null; schedule_timezone: string; schedule_enabled: boolean;
  next_run_at: string | null; created_at: string; updated_at: string;
  last_run: { id: string; status: RunStatus; created_at: string; started_at: string | null; finished_at: string | null } | null;
}
export interface JobInput {
  name: string; environment_id: string; steps: string[][];
  schedule_cron: string | null; schedule_timezone: string; schedule_enabled: boolean;
}
export interface ApiToken { id: string; name: string; prefix: string; created_at: string; last_used_at: string | null; revoked_at: string | null }

const TOKEN_KEY = "dbtui.apiToken";
export const getToken = (): string => localStorage.getItem(TOKEN_KEY) ?? import.meta.env.VITE_DEV_API_TOKEN ?? "";
export const setToken = (token: string): void => localStorage.setItem(TOKEN_KEY, token);

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api/v1${path}`, {
    method,
    headers: { Authorization: `Bearer ${getToken()}`, ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = typeof data.detail === "string" ? data.detail : (data.detail?.[0]?.msg ?? detail);
    } catch { /* not JSON */ }
    if (res.status === 401) detail = "Missing or invalid API token. Set it in Settings.";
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
  createProject: (body: { name: string; git_url: string; subdir: string }) => request<Project>("POST", "/projects", body),
  deleteProject: (id: string) => request<void>("DELETE", `/projects/${id}`),
  createEnvironment: (projectId: string, body: Omit<Environment, "id" | "project_id" | "connection_name">) =>
    request<Environment>("POST", `/projects/${projectId}/environments`, body),
  deleteEnvironment: (id: string) => request<void>("DELETE", `/environments/${id}`),
  adapters: () => request<Adapter[]>("GET", "/adapters"),
  connections: () => request<Connection[]>("GET", "/connections"),
  createConnection: (body: { name: string; adapter: string; values: Record<string, string> }) =>
    request<Connection>("POST", "/connections", body),
  updateConnection: (id: string, values: Record<string, string>) => request<Connection>("PATCH", `/connections/${id}`, { values }),
  deleteConnection: (id: string) => request<void>("DELETE", `/connections/${id}`),
  jobs: () => request<Job[]>("GET", "/jobs"),
  createJob: (body: JobInput) => request<Job>("POST", "/jobs", body),
  updateJob: (id: string, body: Partial<JobInput>) => request<Job>("PATCH", `/jobs/${id}`, body),
  deleteJob: (id: string) => request<void>("DELETE", `/jobs/${id}`),
  tokens: () => request<ApiToken[]>("GET", "/tokens"),
  createToken: (name: string) => request<ApiToken & { token: string }>("POST", "/tokens", { name }),
  revokeToken: (id: string) => request<void>("DELETE", `/tokens/${id}`),
};

/** Follow a run's log (Server-Sent Events over fetch, so the token can be sent as a header). */
export async function followLogs(runId: string, onLine: (line: string) => void, signal: AbortSignal): Promise<RunStatus | null> {
  const res = await fetch(`/api/v1/runs/${runId}/logs`, { headers: { Authorization: `Bearer ${getToken()}` }, signal });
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
      const data = event.split("\n").find((l) => l.startsWith("data: "))?.slice(6);
      if (data === undefined) continue;
      if (isEnd) final = (JSON.parse(data) as { status: RunStatus }).status;
      else onLine(JSON.parse(data) as string);
    }
  }
  return final;
}
