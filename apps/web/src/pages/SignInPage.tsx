import { LogIn, ShieldCheck } from "lucide-react";
import { useState, type FormEvent } from "react";
import { access } from "../api-access";
import { ErrorBanner, Field, useLoad } from "../components/ui";
import { PRODUCT_NAME } from "../brand";

function SignIn({ onSignedIn }: { onSignedIn: () => Promise<void> }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await access.login(email.trim(), password);
      await onSignedIn();
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <form className="signin__form" onSubmit={submit} aria-labelledby="signin-title">
      <h1 id="signin-title">Sign in</h1>
      <Field label="Email">
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required />
      </Field>
      <Field label="Password">
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
          required
        />
      </Field>
      <ErrorBanner error={error} />
      <button className="btn btn--primary" type="submit" disabled={busy}>
        <LogIn size={14} aria-hidden="true" />
        Sign in
      </button>
      <p className="muted small">No account? Ask an admin to add you.</p>
    </form>
  );
}

function FirstAdmin({ onSignedIn }: { onSignedIn: () => Promise<void> }) {
  const [form, setForm] = useState({ token: "", email: "", name: "", password: "" });
  const [error, setError] = useState<unknown>(null);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      await access.setup(form.token.trim(), {
        email: form.email.trim(),
        name: form.name.trim(),
        password: form.password,
      });
      await onSignedIn();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <form className="signin__form" onSubmit={submit} aria-labelledby="setup-title">
      <h1 id="setup-title">Create the first admin</h1>
      <p className="muted">
        Nobody has an account yet. Prove you run this server with one of its bootstrap tokens (
        <code>DBTUI_API_TOKENS</code>); it is used for this request only.
      </p>
      <Field label="Bootstrap token">
        <input
          type="password"
          className="mono"
          value={form.token}
          onChange={set("token")}
          autoComplete="off"
          required
        />
      </Field>
      <Field label="Your name">
        <input value={form.name} onChange={set("name")} autoComplete="name" required maxLength={100} />
      </Field>
      <Field label="Email">
        <input type="email" value={form.email} onChange={set("email")} autoComplete="username" required />
      </Field>
      <Field label="Password" hint="At least 12 characters">
        <input
          type="password"
          value={form.password}
          onChange={set("password")}
          autoComplete="new-password"
          minLength={12}
          required
        />
      </Field>
      <ErrorBanner error={error} />
      <button className="btn btn--primary" type="submit">
        <ShieldCheck size={14} aria-hidden="true" />
        Create admin and sign in
      </button>
    </form>
  );
}

export function SignInPage({ onSignedIn }: { onSignedIn: () => Promise<void> }) {
  const status = useLoad(() => access.status());
  return (
    <main className="signin">
      <div className="signin__card">
        <div className="brand">{PRODUCT_NAME}</div>
        <ErrorBanner error={status.error} />
        {status.data &&
          (status.data.setup_required ? <FirstAdmin onSignedIn={onSignedIn} /> : <SignIn onSignedIn={onSignedIn} />)}
      </div>
    </main>
  );
}
