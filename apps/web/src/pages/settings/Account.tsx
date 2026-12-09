import { UserRound } from "lucide-react";
import { useState, type FormEvent } from "react";
import { ROLE_HELP } from "../../api-access";
import { access } from "../../api-access";
import { useAuth } from "../../auth";
import { ErrorBanner, Field } from "../../components/ui";

export function Account() {
  const { me } = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function change(e: FormEvent) {
    e.preventDefault();
    setDone(false);
    try {
      await access.changePassword(current, next);
      setCurrent("");
      setNext("");
      setError(null);
      setDone(true);
    } catch (err) {
      setError(err);
    }
  }

  return (
    <section className="card" aria-labelledby="account">
      <header className="card__header">
        <div>
          <h2 id="account">
            <UserRound size={16} aria-hidden="true" />
            Your account
          </h2>
          <p className="muted">
            {me.user ? `${me.user.name} · ${me.user.email}` : me.name} · <strong>{me.role}</strong>:{" "}
            {ROLE_HELP[me.role].toLowerCase()}.
          </p>
        </div>
      </header>
      {me.user && (
        <form className="card__body form-grid" onSubmit={change} aria-label="Change password">
          <Field label="Current password">
            <input
              type="password"
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
              autoComplete="current-password"
              required
            />
          </Field>
          <Field label="New password" hint="At least 12 characters. Signs out your other browsers.">
            <input
              type="password"
              value={next}
              onChange={(e) => setNext(e.target.value)}
              autoComplete="new-password"
              minLength={12}
              required
            />
          </Field>
          <div className="form-actions">
            <button className="btn btn--secondary" type="submit">
              Change password
            </button>
          </div>
          {done && (
            <p className="badge badge--success" role="status">
              Password changed
            </p>
          )}
          <ErrorBanner error={error} />
        </form>
      )}
    </section>
  );
}
