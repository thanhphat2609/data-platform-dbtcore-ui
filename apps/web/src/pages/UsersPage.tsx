import { Ban, CheckCircle2, UserPlus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { access, ROLE_HELP, ROLES, type Role, type User } from "../api-access";
import { useAuth } from "../auth";
import { Empty, ErrorBanner, Field, Loading, PageHeader, useLoad } from "../components/ui";
import { ago } from "../format";

function NewUser({ onAdded }: { onAdded: () => void }) {
  const empty = { email: "", name: "", role: "viewer" as Role, password: "" };
  const [form, setForm] = useState(empty);
  const [error, setError] = useState<unknown>(null);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });

  async function add(e: FormEvent) {
    e.preventDefault();
    try {
      await access.createUser({ ...form, email: form.email.trim(), name: form.name.trim() });
      setForm(empty);
      setError(null);
      onAdded();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <form className="card__body form-grid" onSubmit={add} aria-label="Add a user">
      <Field label="Name">
        <input value={form.name} onChange={set("name")} required maxLength={100} />
      </Field>
      <Field label="Email">
        <input type="email" value={form.email} onChange={set("email")} required autoComplete="off" />
      </Field>
      <Field label="Role" hint={ROLE_HELP[form.role]}>
        <select value={form.role} onChange={set("role")}>
          {ROLES.map((r) => (
            <option key={r}>{r}</option>
          ))}
        </select>
      </Field>
      <Field label="First password" hint="Pass it on safely; they can change it in Settings">
        <input
          type="password"
          value={form.password}
          onChange={set("password")}
          minLength={12}
          required
          autoComplete="new-password"
        />
      </Field>
      <div className="form-actions">
        <button className="btn btn--primary" type="submit">
          <UserPlus size={14} aria-hidden="true" />
          Add user
        </button>
      </div>
      <ErrorBanner error={error} />
    </form>
  );
}

function UserRow({ u, self, onChange }: { u: User; self: boolean; onChange: (body: object) => void }) {
  const resetPassword = () => {
    const password = prompt(`New password for ${u.email} (at least 12 characters). It signs them out everywhere.`);
    if (password) onChange({ password });
  };
  return (
    <tr>
      <td>
        {u.name}
        {self && <span className="muted"> (you)</span>}
      </td>
      <td className="mono">{u.email}</td>
      <td>
        <select
          aria-label={`Role of ${u.email}`}
          value={u.role}
          onChange={(e) => onChange({ role: e.target.value })}
          disabled={u.disabled}
        >
          {ROLES.map((r) => (
            <option key={r}>{r}</option>
          ))}
        </select>
      </td>
      <td className="muted nowrap">{u.last_login_at ? ago(u.last_login_at) : "Never"}</td>
      <td>
        {u.disabled ? (
          <span className="badge badge--cancelled">
            <Ban size={14} aria-hidden="true" />
            Disabled
          </span>
        ) : (
          <span className="badge badge--success">
            <CheckCircle2 size={14} aria-hidden="true" />
            Active
          </span>
        )}
      </td>
      <td className="cell-actions">
        <button className="btn btn--ghost" type="button" onClick={resetPassword}>
          Reset password
        </button>
        {!self && (
          <button className="btn btn--ghost" type="button" onClick={() => onChange({ disabled: !u.disabled })}>
            {u.disabled ? "Enable" : "Disable"}
          </button>
        )}
      </td>
    </tr>
  );
}

export function UsersPage() {
  const { me } = useAuth();
  const users = useLoad(() => access.users());
  const [error, setError] = useState<unknown>(null);
  const change = (id: string) => (body: object) =>
    access.updateUser(id, body).then(() => {
      setError(null);
      void users.reload();
    }, setError);

  return (
    <>
      <PageHeader title="Users" />
      <p className="lead">
        Everyone who signs in. Viewers see; developers also run and edit jobs; admins also manage connections, projects,
        users and the audit log. A change of role or password signs the user out everywhere.
      </p>
      <section className="card" aria-labelledby="add-user">
        <header className="card__header">
          <h2 id="add-user">Add a user</h2>
        </header>
        <NewUser onAdded={() => void users.reload()} />
      </section>
      <ErrorBanner error={users.error} onRetry={users.reload} />
      <ErrorBanner error={error} />
      {users.loading ? (
        <Loading what="users" />
      ) : !users.data ? null : users.data.length === 0 ? (
        <Empty title="No users">Add the first one above.</Empty>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>Name</th>
              <th>Email</th>
              <th>Role</th>
              <th>Last sign-in</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {users.data?.map((u) => (
              <UserRow key={u.id} u={u} self={u.id === me.user?.id} onChange={change(u.id)} />
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
