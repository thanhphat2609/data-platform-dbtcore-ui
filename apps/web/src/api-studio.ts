// The Studio API: each person's working copy of a project (branch, files, commit, compile, preview).
import { request } from "./api";

export type ChangeKind = "added" | "modified" | "deleted" | "renamed";
export interface Change {
  path: string;
  status: ChangeKind;
}
export interface WorkspaceStatus {
  head: string | null;
  ahead: number;
  behind: number;
  remote_exists: boolean;
  changes: Change[];
}
export interface Workspace {
  open: boolean;
  branch: string | null;
  base_branch: string | null;
  environment_id: string | null;
  dev_schema: string;
  protected: boolean; // an environment deploys from this branch: no commits from the Studio
  status: WorkspaceStatus | null;
}
export interface OpenWorkspace {
  branch: string;
  create_from?: string | null;
  environment_id?: string | null;
  dev_schema?: string | null;
}
export interface Branches {
  default: string | null;
  branches: string[];
  protected: string[];
}
export interface StudioFile {
  path: string;
  size: number;
}
/** What compile or preview returned: compiled SQL, rows, and dbt's errors if it failed. */
export interface DbtOutput {
  ok: boolean;
  compiled: string | null;
  columns: string[];
  rows: unknown[][];
  errors: string[];
  log: string[];
}
export type DbtInput = { path: string } | { sql: string };
/** A dbt command run in the Studio terminal. */
export interface TerminalCommand {
  id: string;
  command: string[];
  branch: string;
  dev_schema: string;
  status: "running" | "success" | "failed" | "cancelled";
  exit_code: number | null;
  error: string | null;
  started_at: string;
  finished_at: string | null;
}

const q = (path: string) => `path=${encodeURIComponent(path)}`;

export const studio = (projectId: string) => {
  const base = `/studio/${projectId}`;
  return {
    get: () => request<Workspace>("GET", base),
    open: (body: OpenWorkspace) => request<Workspace>("PUT", base, body),
    branches: () => request<Branches>("GET", `${base}/branches`),
    files: () => request<{ files: StudioFile[]; subdir: string; truncated: boolean }>("GET", `${base}/files`),
    read: (path: string) => request<{ path: string; content: string }>("GET", `${base}/file?${q(path)}`),
    write: (path: string, content: string) => request<void>("PUT", `${base}/file?${q(path)}`, { content }),
    remove: (path: string) => request<void>("DELETE", `${base}/file?${q(path)}`),
    move: (from_path: string, to_path: string) => request<void>("POST", `${base}/move`, { from_path, to_path }),
    diff: () => request<{ diff: string }>("GET", `${base}/diff`),
    discard: (paths: string[] | null) => request<Workspace>("POST", `${base}/discard`, { paths }),
    commit: (message: string) => request<Workspace>("POST", `${base}/commit`, { message }),
    pull: () => request<Workspace>("POST", `${base}/pull`),
    pullRequest: (title: string, body: string) =>
      request<{ url: string; kind: "created" | "existing" | "compare" }>("POST", `${base}/pull-request`, {
        title,
        body,
      }),
    compile: (input: DbtInput) => request<DbtOutput>("POST", `${base}/compile`, input),
    preview: (input: DbtInput, limit = 100) => request<DbtOutput>("POST", `${base}/preview`, { ...input, limit }),
    commands: () => request<TerminalCommand[]>("GET", `${base}/commands`),
    command: (id: string) => request<TerminalCommand>("GET", `${base}/commands/${id}`),
    runCommand: (command: string) => request<TerminalCommand>("POST", `${base}/commands`, { command }),
    cancelCommand: (id: string) => request<TerminalCommand>("POST", `${base}/commands/${id}/cancel`),
    commandLogsUrl: (id: string) => `/api/v1${base}/commands/${id}/logs`,
  };
};
export type StudioApi = ReturnType<typeof studio>;
