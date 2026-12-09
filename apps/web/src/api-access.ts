// Sign-in, users, API tokens and the audit log.
import { request } from "./api";

export type Role = "viewer" | "developer" | "admin";
export const ROLES: Role[] = ["viewer", "developer", "admin"];
export const ROLE_HELP: Record<Role, string> = {
  viewer: "Sees runs, jobs, lineage and projects",
  developer: "Also runs, cancels and edits jobs",
  admin: "Also manages connections, projects, users and the audit log",
};

export interface User {
  id: string;
  email: string;
  name: string;
  role: Role;
  created_at: string;
  last_login_at: string | null;
  disabled: boolean;
}
export interface Me {
  kind: "user" | "token" | "bootstrap";
  name: string;
  role: Role;
  project_id: string | null;
  user: User | null;
}
export interface ApiToken {
  id: string;
  name: string;
  prefix: string;
  role: Role;
  project_id: string | null;
  project_name: string | null;
  owner_email: string | null;
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
}
export interface AuditEvent {
  id: string;
  at: string;
  actor_kind: string;
  actor_id: string | null;
  actor_name: string;
  action: string;
  target_id: string | null;
  detail: string | null;
}

export const access = {
  status: () => request<{ setup_required: boolean }>("GET", "/auth/status"),
  me: () => request<Me>("GET", "/auth/me"),
  login: (email: string, password: string) => request<User>("POST", "/auth/login", { email, password }),
  logout: () => request<void>("POST", "/auth/logout"),
  changePassword: (current_password: string, new_password: string) =>
    request<void>("POST", "/auth/password", { current_password, new_password }),
  /** The first admin: only with a bootstrap token, sent for this call only (never stored). */
  setup: async (bootstrapToken: string, body: { email: string; name: string; password: string }) => {
    const res = await fetch("/api/v1/auth/setup", {
      method: "POST",
      headers: { Authorization: `Bearer ${bootstrapToken}`, "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok)
      throw new Error(((await res.json().catch(() => ({}))) as { detail?: string }).detail ?? res.statusText);
    return (await res.json()) as User;
  },
  users: () => request<User[]>("GET", "/users"),
  createUser: (body: { email: string; name: string; role: Role; password: string }) =>
    request<User>("POST", "/users", body),
  updateUser: (id: string, body: Partial<{ name: string; role: Role; disabled: boolean; password: string }>) =>
    request<User>("PATCH", `/users/${id}`, body),
  tokens: () => request<ApiToken[]>("GET", "/tokens"),
  createToken: (name: string, role: Role, projectId: string) =>
    request<ApiToken & { token: string }>("POST", "/tokens", { name, role, project_id: projectId || null }),
  revokeToken: (id: string) => request<void>("DELETE", `/tokens/${id}`),
  audit: (params: URLSearchParams) => request<AuditEvent[]>("GET", `/audit?${params}`),
};
