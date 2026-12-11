import { Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, type Connection, type Project } from "../../api";
import { ErrorBanner, Field, useLoad } from "../../components/ui";

export function NewEnvironmentForm({
  project,
  connections,
  onDone,
}: {
  project: Project;
  connections: Connection[];
  onDone: () => void;
}) {
  const [form, setForm] = useState({
    name: "",
    git_branch: "main",
    connection_id: connections[0]?.id ?? "",
    target_schema: "",
    threads: 4,
  });
  const [error, setError] = useState<unknown>(null);
  const adapters = useLoad(() => api.adapters());
  const adapterOf = (type: string) => adapters.data?.find((a) => a.type === type);
  const chosen = connections.find((c) => c.id === form.connection_id);
  const schemaLabel = (chosen && adapterOf(chosen.adapter)?.schema_label) || "Schema";
  if (connections.length === 0) {
    return (
      <p className="muted">
        Add a <Link to="/connections">connection</Link> before creating environments.
      </p>
    );
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      await api.createEnvironment(project.id, form);
      onDone();
    } catch (err) {
      setError(err);
    }
  }
  return (
    <form className="form-grid form-grid--inline" onSubmit={submit} aria-label={`New environment for ${project.name}`}>
      <Field label="Environment" hint="Also the dbt target name">
        <input
          value={form.name}
          placeholder="qa"
          onChange={(e) => setForm({ ...form, name: e.target.value })}
          required
        />
      </Field>
      <Field label="Branch">
        <input
          className="mono"
          value={form.git_branch}
          onChange={(e) => setForm({ ...form, git_branch: e.target.value })}
          required
        />
      </Field>
      <Field label="Connection">
        <select value={form.connection_id} onChange={(e) => setForm({ ...form, connection_id: e.target.value })}>
          {connections.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name} ({adapterOf(c.adapter)?.label ?? c.adapter})
            </option>
          ))}
        </select>
      </Field>
      <Field label={`Target ${schemaLabel.toLowerCase()}`}>
        <input
          className="mono"
          value={form.target_schema}
          placeholder="analytics_qa"
          onChange={(e) => setForm({ ...form, target_schema: e.target.value })}
          required
        />
      </Field>
      <Field label="Threads">
        <input
          type="number"
          min={1}
          max={64}
          value={form.threads}
          onChange={(e) => setForm({ ...form, threads: Number(e.target.value) })}
        />
      </Field>
      <div className="form-actions">
        <button className="btn btn--secondary" type="submit">
          <Plus size={14} aria-hidden="true" />
          Add
        </button>
      </div>
      <ErrorBanner error={error} />
    </form>
  );
}
