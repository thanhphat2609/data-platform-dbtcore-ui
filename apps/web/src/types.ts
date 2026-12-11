// Shapes of what the API sends and takes: runs, projects, environments, connections, jobs.
import type { Outcome } from "./api-notifications";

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
  type: "string" | "integer" | "boolean" | "secret";
  required: boolean;
  default: string | number | boolean | null;
  help: string;
  placeholder: string;
  choices: [string, string][];
  /** Shown only while another field has one of these values: [field, values]. */
  show_if: [string, string[]] | null;
  advanced: boolean;
  multiline: boolean;
}
export interface Adapter {
  type: string;
  label: string;
  fields: AdapterField[];
  schema_field: string;
  schema_label: string;
}
export interface ConnectionTestResult {
  ok: boolean;
  output: string[];
  hint: string | null;
}
export interface Connection {
  id: string;
  name: string;
  adapter: string;
  config: Record<string, string | number | boolean>;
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
  notify_on: Outcome[];
  notify_channel_ids: string[];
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
  notify_on: Outcome[];
  notify_channel_ids: string[];
}
