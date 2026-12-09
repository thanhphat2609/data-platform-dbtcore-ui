// Types of the lineage and run results API (dbt artifacts).
/** dbt's own status of a node in one command: success, error, skipped (models); pass, fail, warn (tests). */
export type DbtStatus = string;
export interface LastResult {
  status: DbtStatus;
  run_id: string;
  task: string | null;
  finished_at: string | null;
  execution_time: number;
  message: string | null;
  failures: number | null;
}
export interface LineageNode {
  id: string;
  name: string;
  resource_type: string;
  package: string;
  materialized: string | null;
  tags: string[];
  depends_on: string[];
  last: LastResult | null;
  tests: { total: number; passed: number; failed: number; warned: number };
}
export interface Lineage {
  environment_id: string;
  run_id: string | null;
  generated_at: string | null;
  dbt_version: string | null;
  nodes: LineageNode[];
}
export interface NodeDetail {
  node: LineageNode;
  path: string;
  description: string;
  relation: string | null;
  columns: { name: string; description: string; data_type: string | null; tests: string[] }[];
  tests: { id: string; name: string; test_name: string | null; column_name: string | null; last: LastResult | null }[];
  raw_code: string;
  compiled_code: string | null;
  parents: string[];
  children: string[];
  history: { run_id: string; created_at: string; status: DbtStatus; execution_time: number }[];
}
export interface RunResult {
  unique_id: string;
  name: string;
  resource_type: string;
  task: string | null;
  status: DbtStatus;
  execution_time: number;
  message: string | null;
  failures: number | null;
  rows_affected: number | null;
}
