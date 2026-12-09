import { Can } from "../auth";
import { Database, KeyRound, Pencil, Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, type Adapter, type Connection } from "../api";
import { Empty, ErrorBanner, Field, Loading, PageHeader, useLoad } from "../components/ui";

/** One form for create and edit. Fields come from the adapter's dbt profile fields. */
function ConnectionForm({
  adapters,
  existing,
  onDone,
}: {
  adapters: Adapter[];
  existing?: Connection;
  onDone: () => void;
}) {
  const [adapterType, setAdapterType] = useState(existing?.adapter ?? adapters[0]?.type ?? "");
  const [name, setName] = useState(existing?.name ?? "");
  const [values, setValues] = useState<Record<string, string>>(
    Object.fromEntries(Object.entries(existing?.config ?? {}).map(([k, v]) => [k, String(v)])),
  );
  const [error, setError] = useState<unknown>(null);
  const adapter = adapters.find((a) => a.type === adapterType);

  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      if (existing) await api.updateConnection(existing.id, values);
      else await api.createConnection({ name, adapter: adapterType, values });
      onDone();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <form
      className="panel form-grid"
      onSubmit={submit}
      aria-label={existing ? `Edit ${existing.name}` : "New connection"}
    >
      {!existing && (
        <>
          <Field label="Name">
            <input value={name} onChange={(e) => setName(e.target.value)} placeholder="warehouse-prod" required />
          </Field>
          <Field label="Adapter">
            <select
              value={adapterType}
              onChange={(e) => {
                setAdapterType(e.target.value);
                setValues({});
              }}
            >
              {adapters.map((a) => (
                <option key={a.type} value={a.type}>
                  {a.label}
                </option>
              ))}
            </select>
          </Field>
        </>
      )}
      {adapter?.fields.map((f) => {
        const isSet = existing?.secrets_set.includes(f.name);
        return (
          <Field
            key={f.name}
            label={`${f.label}${f.required && f.default === null ? "" : " (optional)"}`}
            hint={
              f.type === "secret"
                ? isSet
                  ? "Stored encrypted. Leave empty to keep it."
                  : "Stored encrypted, never shown again."
                : f.help || undefined
            }
          >
            <input
              type={f.type === "secret" ? "password" : f.type === "integer" ? "number" : "text"}
              autoComplete={f.type === "secret" ? "new-password" : "off"}
              value={values[f.name] ?? ""}
              placeholder={f.type === "secret" && isSet ? "••••••••" : f.default !== null ? String(f.default) : ""}
              required={f.required && f.default === null && !(f.type === "secret" && isSet)}
              onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}
            />
          </Field>
        );
      })}
      <div className="form-actions">
        <button className="btn btn--primary" type="submit">
          {existing ? "Save" : "Create connection"}
        </button>
      </div>
      <ErrorBanner error={error} />
    </form>
  );
}

export function ConnectionsPage() {
  const connections = useLoad(() => api.connections());
  const adapters = useLoad(() => api.adapters());
  const [editing, setEditing] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const done = () => {
    setEditing(null);
    void connections.reload();
  };

  return (
    <>
      <PageHeader title="Connections">
        <Can role="admin">
          <button
            className="btn btn--primary"
            type="button"
            onClick={() => setEditing(editing === "new" ? null : "new")}
            aria-expanded={editing === "new"}
          >
            <Plus size={14} aria-hidden="true" />
            New connection
          </button>
        </Can>
      </PageHeader>
      <p className="lead">
        Warehouse credentials for environments. Passwords are encrypted at rest, never returned by the API, and reach
        dbt as environment variables, never written to disk.
      </p>
      {editing === "new" && adapters.data && <ConnectionForm adapters={adapters.data} onDone={done} />}
      <ErrorBanner error={connections.error} onRetry={connections.reload} />
      <ErrorBanner error={error} />
      {connections.loading && <Loading what="connections" />}
      {connections.data?.length === 0 && (
        <Empty
          icon={Database}
          title="No connections yet"
          action={
            <Can role="admin">
              <button className="btn btn--primary" type="button" onClick={() => setEditing("new")}>
                <Plus size={14} aria-hidden="true" />
                New connection
              </button>
            </Can>
          }
        >
          A connection holds a warehouse&apos;s host and credentials. Environments use it to run dbt.
        </Empty>
      )}
      <div className="cards">
        {connections.data?.map((c) => {
          const label = adapters.data?.find((a) => a.type === c.adapter)?.label ?? c.adapter;
          return (
            <section key={c.id} className="card" aria-label={`Connection ${c.name}`}>
              <header className="card__header">
                <div>
                  <h2>
                    <Database size={16} aria-hidden="true" />
                    {c.name}
                  </h2>
                  <p className="muted">{label}</p>
                </div>
                <div className="toolbar__actions">
                  <Can role="admin">
                    <button
                      className="btn btn--icon"
                      type="button"
                      aria-label={`Edit ${c.name}`}
                      onClick={() => setEditing(editing === c.id ? null : c.id)}
                    >
                      <Pencil size={14} aria-hidden="true" />
                    </button>
                  </Can>
                  <Can role="admin">
                    <button
                      className="btn btn--icon"
                      type="button"
                      aria-label={`Delete ${c.name}`}
                      onClick={() =>
                        confirm(`Delete connection ${c.name}?`) && api.deleteConnection(c.id).then(done, setError)
                      }
                    >
                      <Trash2 size={14} aria-hidden="true" />
                    </button>
                  </Can>
                </div>
              </header>
              <dl className="kv card__body">
                {Object.entries(c.config).map(([k, v]) => (
                  <div key={k}>
                    <dt>{k}</dt>
                    <dd className="mono">{String(v)}</dd>
                  </div>
                ))}
                {c.secrets_set.map((k) => (
                  <div key={k}>
                    <dt>{k}</dt>
                    <dd className="secret">
                      <KeyRound size={12} aria-hidden="true" />
                      set (encrypted)
                    </dd>
                  </div>
                ))}
              </dl>
              {editing === c.id && adapters.data && (
                <div className="card__body">
                  <ConnectionForm adapters={adapters.data} existing={c} onDone={done} />
                </div>
              )}
            </section>
          );
        })}
      </div>
    </>
  );
}
