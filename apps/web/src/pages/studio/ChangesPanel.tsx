// Changed files, their diff, discard, commit and push, and opening a pull request.
import { ExternalLink, GitCommitHorizontal, GitPullRequest, Undo2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import type { StudioApi, Workspace } from "../../api-studio";
import { ErrorBanner, Field } from "../../components/ui";

function DiffView({ diff }: { diff: string }) {
  return (
    <pre className="code studio-diff" aria-label="Diff">
      {diff.split("\n").map((line, i) => {
        const kind = line.startsWith("+++") || line.startsWith("---") ? "file" : line[0];
        const cls = kind === "+" ? "add" : kind === "-" ? "del" : kind === "@" ? "hunk" : kind === "file" ? "file" : "";
        return (
          <span key={i} className={cls ? `studio-diff__${cls}` : undefined}>
            {line}
            {"\n"}
          </span>
        );
      })}
    </pre>
  );
}

interface Props {
  ws: Workspace;
  client: StudioApi;
  onChanged: (ws: Workspace) => void;
  onDiscarded: () => void;
}

export function ChangesPanel({ ws, client, onChanged, onDiscarded }: Props) {
  const changes = ws.status?.changes ?? [];
  const [diff, setDiff] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [pr, setPr] = useState<{ url: string; kind: string } | null>(null);
  const key = changes.map((c) => c.path + c.status).join("|");

  useEffect(() => {
    if (!key) return setDiff("");
    client.diff().then((d) => setDiff(d.diff), setError);
  }, [client, key]);

  const act = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };
  const commit = (e: FormEvent) => {
    e.preventDefault();
    void act(async () => {
      onChanged(await client.commit(message));
      setMessage("");
    });
  };
  const discard = (paths: string[] | null) => {
    const what = paths ? paths[0] : "all your changes";
    if (!window.confirm(`Discard ${what}? This cannot be undone.`)) return;
    void act(async () => {
      onChanged(await client.discard(paths));
      onDiscarded();
    });
  };
  const openPr = () =>
    act(async () => {
      const title = window.prompt("Pull request title", ws.branch ?? "");
      if (title) setPr(await client.pullRequest(title, ""));
    });
  const pushed = ws.status?.remote_exists && !ws.status.ahead;

  return (
    <div className="studio-changes">
      <ErrorBanner error={error} />
      {changes.length === 0 ? (
        <p className="muted small">
          No uncommitted changes{pushed ? `: ${ws.branch} is pushed.` : "."}{" "}
          {pushed && ws.branch !== ws.base_branch && (
            <button className="btn btn--secondary" type="button" disabled={busy} onClick={() => void openPr()}>
              <GitPullRequest size={14} aria-hidden="true" /> Pull request into {ws.base_branch}
            </button>
          )}
        </p>
      ) : (
        <>
          <ul className="plain-list studio-changes__list">
            {changes.map((c) => (
              <li key={c.path}>
                <span className={`tree__change tree__change--${c.status}`}>{c.status}</span>
                <span className="mono small">{c.path}</span>
                <button
                  className="btn btn--ghost btn--icon"
                  type="button"
                  title={`Discard ${c.path}`}
                  aria-label={`Discard ${c.path}`}
                  onClick={() => discard([c.path])}
                >
                  <Undo2 size={14} aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
          {ws.protected ? (
            <p className="banner banner--notice">
              An environment deploys from {ws.branch}: switch to your own branch to commit.
            </p>
          ) : (
            <form className="studio-commit" onSubmit={commit}>
              <Field label="Commit message">
                <input value={message} onChange={(e) => setMessage(e.target.value)} required maxLength={5000} />
              </Field>
              <button className="btn btn--primary" type="submit" disabled={busy || !message.trim()}>
                <GitCommitHorizontal size={14} aria-hidden="true" /> {busy ? "Pushing…" : "Commit and push"}
              </button>
              <button className="btn btn--ghost" type="button" disabled={busy} onClick={() => discard(null)}>
                Discard all
              </button>
            </form>
          )}
          <DiffView diff={diff} />
        </>
      )}
      {pr && (
        <p className="banner banner--notice">
          {pr.kind === "compare" ? "Finish the pull request on GitHub: " : "Pull request: "}
          <a href={pr.url} target="_blank" rel="noreferrer">
            {pr.url} <ExternalLink size={12} aria-hidden="true" />
          </a>
        </p>
      )}
    </div>
  );
}
