// Typed client for the API. Signed-in browsers use a session cookie; scripts may store an API token.
import type { Lineage, NodeDetail, RunResult } from "./types-lineage";
export type * from "./types-lineage";
export type * from "./api-access";
export type * from "./types";
import type {
  Run,
  Environment,
  Project,
  ProjectInput,
  ProjectPatch,
  AccessCheck,
  GitHubStatus,
  Adapter,
  Connection,
  ConnectionTestResult,
  Job,
  JobInput,
} from "./types";

const TOKEN_KEY = "dbtui.apiToken";
/** An API token stored in this browser: only scripts (screenshots) set one; people sign in. */
export const getToken = (): string => localStorage.getItem(TOKEN_KEY) ?? "";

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
  createConnection: (body: { name: string; adapter: string; values: Record<string, string | boolean> }) =>
    request<Connection>("POST", "/connections", body),
  updateConnection: (id: string, values: Record<string, string | boolean>) =>
    request<Connection>("PATCH", `/connections/${id}`, { values }),
  testConnection: (id: string) => request<ConnectionTestResult>("POST", `/connections/${id}/test`),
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
