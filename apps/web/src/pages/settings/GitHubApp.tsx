import { CheckCircle2, CircleDashed, Copy, Github } from "lucide-react";
import { useState, type ReactNode } from "react";
import { api } from "../../api";
import { ErrorBanner, useLoad } from "../../components/ui";

function Check({ ok, children }: { ok: boolean; children: ReactNode }) {
  return (
    <li className={`badge ${ok ? "badge--success" : "badge--queued"}`}>
      {ok ? <CheckCircle2 size={14} aria-hidden="true" /> : <CircleDashed size={14} aria-hidden="true" />}
      {children}
    </li>
  );
}

export function GitHubApp() {
  const [check, setCheck] = useState(false);
  const status = useLoad(() => api.github(check), [check]);
  const [copied, setCopied] = useState(false);
  const s = status.data;
  return (
    <section className="card" aria-labelledby="github-app">
      <header className="card__header">
        <div>
          <h2 id="github-app">
            <Github size={16} aria-hidden="true" />
            GitHub
          </h2>
          <p className="muted">
            The webhook starts jobs on pull requests and merges. With a GitHub App, results also show as checks on pull
            requests, and projects can clone with the App. Configured with environment variables on the server: see{" "}
            <em>docs/infrastructure/github.md</em>.
          </p>
        </div>
        {s?.configured && (
          <button
            className="btn btn--secondary"
            type="button"
            onClick={() => (check ? void status.reload() : setCheck(true))}
          >
            Test connection
          </button>
        )}
      </header>
      <div className="card__body">
        <ErrorBanner error={status.error} />
        {s && (
          <>
            <ul className="checklist">
              <Check ok={s.webhook_secret_set}>Webhook secret (needed for pull request and merge triggers)</Check>
              <Check ok={s.configured}>
                GitHub App ID and private key (for checks and App access){s.app_id ? `: app ${s.app_id}` : ""}
              </Check>
              <Check ok={s.public_url_set}>Public URL (for the webhook and links from checks)</Check>
              {s.app_name && (
                <Check ok>
                  Connected to{" "}
                  {s.app_url ? (
                    <a href={s.app_url} target="_blank" rel="noreferrer">
                      {s.app_name}
                    </a>
                  ) : (
                    s.app_name
                  )}{" "}
                  on {s.host}
                </Check>
              )}
            </ul>
            {s.error && <ErrorBanner error={s.error} />}
            {s.webhook_url && (
              <div className="field">
                <span className="field__label">Webhook URL</span>
                <div className="reveal">
                  <code className="mono">{s.webhook_url}</code>
                  <button
                    className="btn btn--secondary"
                    type="button"
                    onClick={() => navigator.clipboard.writeText(s.webhook_url!).then(() => setCopied(true))}
                  >
                    <Copy size={14} aria-hidden="true" />
                    {copied ? "Copied" : "Copy"}
                  </button>
                </div>
                <span className="field__hint">
                  Events: Pull request, Push. App permissions: Checks (write), Contents (read), Pull requests (read),
                  Metadata (read).
                </span>
              </div>
            )}
          </>
        )}
      </div>
    </section>
  );
}
