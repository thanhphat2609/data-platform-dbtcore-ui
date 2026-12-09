// Notification channels (admins): Slack, webhooks and email that jobs report their runs to.
import { Bell, CheckCircle2, Hash, Mail, Plus, Send, Webhook } from "lucide-react";
import { useState, type FormEvent } from "react";
import { notifications, type ChannelKind } from "../../api-notifications";
import { useAuth } from "../../auth";
import { Empty, ErrorBanner, Field, Loading, useLoad } from "../../components/ui";

const KINDS: { value: ChannelKind; label: string; hint: string }[] = [
  { value: "slack", label: "Slack", hint: "An incoming webhook URL from a Slack app (hooks.slack.com/…)" },
  { value: "webhook", label: "Webhook", hint: "Any HTTPS endpoint: receives the run as JSON (event run.finished)" },
  { value: "email", label: "Email", hint: "Addresses, comma separated; needs the server's SMTP settings" },
];
const ICONS = { slack: Hash, webhook: Webhook, email: Mail };

export function Notifications() {
  const { can } = useAuth();
  const channels = useLoad(() => notifications.channels());
  const [name, setName] = useState("");
  const [kind, setKind] = useState<ChannelKind>("slack");
  const [target, setTarget] = useState("");
  const [sent, setSent] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const admin = can("admin");

  async function create(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const body =
        kind === "email" ? { name, kind, recipients: target.split(/[,;\s]+/) } : { name, kind, url: target.trim() };
      await notifications.create(body);
      setName("");
      setTarget("");
      void channels.reload();
    } catch (err) {
      setError(err);
    }
  }

  const test = (id: string, channelName: string) => {
    setError(null);
    setSent(null);
    notifications.test(id).then(() => setSent(channelName), setError);
  };
  const remove = (id: string, channelName: string) =>
    confirm(`Delete channel ${channelName}? Jobs stop reporting to it.`) &&
    notifications.remove(id).then(() => channels.reload(), setError);

  const help = KINDS.find((k) => k.value === kind)!;
  return (
    <section className="card" aria-labelledby="notifications">
      <header className="card__header">
        <div>
          <h2 id="notifications">
            <Bell size={16} aria-hidden="true" />
            Notifications
          </h2>
          <p className="muted">
            Where jobs report how their runs ended. Pick channels and outcomes in each job. Webhook URLs are stored
            encrypted and never shown again.
          </p>
        </div>
      </header>
      <div className="card__body">
        {admin && (
          <form className="form-grid" onSubmit={create} aria-label="New notification channel">
            <Field label="Name" hint="Lowercase, e.g. data-alerts">
              <input value={name} onChange={(e) => setName(e.target.value)} maxLength={64} required />
            </Field>
            <Field label="Kind" hint={help.hint}>
              <select value={kind} onChange={(e) => setKind(e.target.value as ChannelKind)}>
                {KINDS.map((k) => (
                  <option key={k.value} value={k.value}>
                    {k.label}
                  </option>
                ))}
              </select>
            </Field>
            <Field label={kind === "email" ? "Recipients" : "Webhook URL"}>
              <input
                className="mono"
                value={target}
                onChange={(e) => setTarget(e.target.value)}
                type={kind === "email" ? "text" : "password"}
                autoComplete="off"
                placeholder={kind === "email" ? "data@example.com, oncall@example.com" : "https://…"}
                required
              />
            </Field>
            <div className="form-actions">
              <button className="btn btn--secondary" type="submit">
                <Plus size={14} aria-hidden="true" />
                Add channel
              </button>
            </div>
          </form>
        )}
        {sent && (
          <div className="banner banner--notice" role="status">
            <CheckCircle2 size={14} aria-hidden="true" /> Test message sent to {sent}.
          </div>
        )}
        <ErrorBanner error={channels.error} onRetry={channels.reload} />
        <ErrorBanner error={error} />
        {channels.loading && <Loading what="channels" />}
      </div>
      {channels.data?.length === 0 ? (
        <div className="card__body">
          <Empty>No channels yet.{admin ? "" : " An admin can add Slack, webhook or email channels."}</Empty>
        </div>
      ) : (
        <table className="table table--inner">
          <thead>
            <tr>
              <th>Name</th>
              <th>Kind</th>
              <th>Sends to</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {channels.data?.map((c) => {
              const Icon = ICONS[c.kind];
              return (
                <tr key={c.id}>
                  <td>{c.name}</td>
                  <td>
                    <span className="nowrap">
                      <Icon size={14} aria-hidden="true" /> {KINDS.find((k) => k.value === c.kind)?.label}
                    </span>
                  </td>
                  <td className="mono muted">{c.kind === "email" ? c.recipients.join(", ") : c.url_host}</td>
                  <td className="cell-actions">
                    {admin && (
                      <>
                        <button className="btn btn--ghost" type="button" onClick={() => test(c.id, c.name)}>
                          <Send size={14} aria-hidden="true" />
                          Test
                        </button>
                        <button className="btn btn--ghost" type="button" onClick={() => remove(c.id, c.name)}>
                          Delete
                        </button>
                      </>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
  );
}
