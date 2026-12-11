import { Can } from "../auth";
import { Database, KeyRound, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { api } from "../api";
import { Empty, ErrorBanner, Loading, PageHeader, useLoad } from "../components/ui";
import { ConnectionForm } from "./ConnectionForm";
import { ConnectionTest } from "./ConnectionTest";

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
              <Can role="admin">
                <ConnectionTest id={c.id} name={c.name} />
              </Can>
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
