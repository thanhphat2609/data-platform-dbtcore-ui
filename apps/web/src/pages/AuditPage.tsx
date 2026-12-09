import { useState } from "react";
import { Link } from "react-router-dom";
import { access, type AuditEvent } from "../api-access";
import { Empty, ErrorBanner, Field, Loading, PageHeader, useLoad } from "../components/ui";
import { ago } from "../format";

const PAGE = 100;

/** What the event touched: a link to a run, a user's email or a token's name, else the id. */
function Target({ e, names }: { e: AuditEvent; names: Map<string, string> }) {
  if (!e.target_id) return <span className="muted">—</span>;
  if (e.action.startsWith("run.")) return <Link to={`/runs/${e.target_id}`}>{e.target_id}</Link>;
  const name = names.get(e.target_id);
  return name ? <span title={e.target_id}>{name}</span> : <span className="mono">{e.target_id}</span>;
}

/** Ids of users and tokens, by what people call them. */
function useNames(): Map<string, string> {
  const users = useLoad(() => access.users());
  const tokens = useLoad(() => access.tokens());
  return new Map([
    ...(users.data ?? []).map((u) => [u.id, u.email] as const),
    ...(tokens.data ?? []).map((t) => [t.id, `token ${t.name}`] as const),
  ]);
}

export function AuditPage() {
  const [actor, setActor] = useState("");
  const [action, setAction] = useState("");
  const [older, setOlder] = useState<AuditEvent[]>([]);
  const params = (before?: string) => {
    const p = new URLSearchParams({ limit: String(PAGE) });
    if (actor.trim()) p.set("actor", actor.trim());
    if (action.trim()) p.set("action", action.trim());
    if (before) p.set("before", before);
    return p;
  };
  const events = useLoad(() => access.audit(params()), [actor, action]);
  const names = useNames();
  const shown = [...(events.data ?? []), ...older];
  const [error, setError] = useState<unknown>(null);
  const loadOlder = () =>
    access.audit(params(shown[shown.length - 1]?.at)).then((more) => setOlder([...older, ...more]), setError);

  return (
    <>
      <PageHeader title="Audit log" />
      <p className="lead">
        Every change made through the UI or the API, and every sign-in, with who did it. Newest first.
      </p>
      <div className="filters">
        <Field label="Who" hint="Part of an email or token name">
          <input value={actor} onChange={(e) => (setOlder([]), setActor(e.target.value))} />
        </Field>
        <Field label="Action" hint="e.g. run., job.update, auth.login">
          <input value={action} onChange={(e) => (setOlder([]), setAction(e.target.value))} />
        </Field>
      </div>
      <ErrorBanner error={events.error} onRetry={events.reload} />
      <ErrorBanner error={error} />
      {events.loading ? (
        <Loading what="the audit log" />
      ) : !events.data ? null : shown.length === 0 ? (
        actor || action ? (
          <Empty
            title="Nothing matches these filters"
            action={
              <button
                className="btn btn--secondary"
                type="button"
                onClick={() => (setOlder([]), setActor(""), setAction(""))}
              >
                Clear filters
              </button>
            }
          />
        ) : (
          <Empty title="Nothing recorded yet">Changes and sign-ins appear here as they happen.</Empty>
        )
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>When</th>
              <th>Who</th>
              <th>Action</th>
              <th>Target</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((e) => (
              <tr key={e.id}>
                <td className="muted nowrap" title={new Date(e.at).toLocaleString()}>
                  {ago(e.at)}
                </td>
                <td>{e.actor_name}</td>
                <td>
                  <code className={e.action.endsWith("_failed") ? "text-failed" : undefined}>{e.action}</code>
                </td>
                <td>
                  <Target e={e} names={names} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {(events.data?.length ?? 0) >= PAGE && (
        <button className="btn btn--secondary" type="button" onClick={() => void loadOlder()}>
          Load older
        </button>
      )}
    </>
  );
}
