import { Can } from "../../auth";
import { CheckCircle2, Copy, KeyRound, Pencil, PlugZap, RefreshCw, X, XCircle } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, type AccessCheck, type GitAuth, type Project, type ProjectPatch } from "../../api";
import { ErrorBanner, Field } from "../../components/ui";
import { GIT_AUTH_LABEL } from "../../format";
import { AccessFields } from "./AccessFields";

function AccessEditor({ project, onDone, onCancel }: { project: Project; onDone: () => void; onCancel: () => void }) {
  const [gitUrl, setGitUrl] = useState(project.git_url);
  const [subdir, setSubdir] = useState(project.subdir);
  const [mode, setMode] = useState<GitAuth>(project.git_auth);
  const [token, setToken] = useState("");
  const [username, setUsername] = useState("");
  const [error, setError] = useState<unknown>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body: ProjectPatch = { git_url: gitUrl, subdir, git_auth: mode };
    if (mode === "token" && token) body.git_token = token;
    if (mode === "token" && username) body.git_username = username;
    try {
      await api.updateProject(project.id, body);
      onDone();
    } catch (err) {
      setError(err);
    }
  }
  return (
    <form className="form-grid" onSubmit={submit} aria-label={`Repository settings for ${project.name}`}>
      <Field label="Git repository">
        <input className="mono" value={gitUrl} onChange={(e) => setGitUrl(e.target.value)} required />
      </Field>
      <Field label="Folder with dbt_project.yml">
        <input className="mono" value={subdir} onChange={(e) => setSubdir(e.target.value)} />
      </Field>
      <AccessFields
        mode={mode}
        setMode={setMode}
        token={token}
        setToken={setToken}
        username={username}
        setUsername={setUsername}
        tokenSet={project.git_auth === "token" && project.git_credentials_set}
      />
      <div className="form-actions form-grid__wide">
        <button className="btn btn--primary" type="submit">
          Save
        </button>
        <button className="btn btn--ghost" type="button" onClick={onCancel}>
          <X size={14} aria-hidden="true" />
          Cancel
        </button>
      </div>
      <div className="form-grid__wide">
        <ErrorBanner error={error} />
      </div>
    </form>
  );
}

export function RepoAccess({ project, onChanged }: { project: Project; onChanged: () => void }) {
  const [editing, setEditing] = useState(false);
  const [checking, setChecking] = useState(false);
  const [result, setResult] = useState<AccessCheck | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function check() {
    setChecking(true);
    setResult(null);
    try {
      setResult(await api.checkAccess(project.id));
    } catch (err) {
      setError(err);
    } finally {
      setChecking(false);
    }
  }
  async function regenerate() {
    if (!confirm("Generate a new deploy key? The old one stops working once you remove it from the repository."))
      return;
    try {
      await api.updateProject(project.id, { regenerate_deploy_key: true });
      onChanged();
    } catch (err) {
      setError(err);
    }
  }
  return (
    <div className="card__body repo-access">
      <div className="repo-access__row">
        <span className="field__label">Repository access</span>
        <span className="pill">
          <KeyRound size={12} aria-hidden="true" /> {GIT_AUTH_LABEL[project.git_auth]}
        </span>
        {project.github_repo && <span className="muted small">GitHub · {project.github_repo}</span>}
        <div className="toolbar__actions">
          <Can role="admin">
            <button className="btn btn--secondary" type="button" onClick={() => void check()} disabled={checking}>
              <PlugZap size={14} aria-hidden="true" />
              {checking ? "Checking…" : "Check access"}
            </button>
          </Can>
          <Can role="admin">
            <button
              className="btn btn--ghost"
              type="button"
              onClick={() => setEditing((v) => !v)}
              aria-expanded={editing}
            >
              <Pencil size={14} aria-hidden="true" />
              Edit
            </button>
          </Can>
        </div>
      </div>
      {result && (
        <p className={`badge ${result.ok ? "badge--success" : "badge--failed"}`} role="status">
          {result.ok ? <CheckCircle2 size={14} aria-hidden="true" /> : <XCircle size={14} aria-hidden="true" />}
          {result.message}
        </p>
      )}
      {project.git_auth === "deploy_key" && project.git_public_key && (
        <div className="deploy-key">
          <p className="small">
            Add this key to the repository as a <strong>read-only deploy key</strong>
            {project.github_repo ? (
              <>
                {" "}
                (GitHub: <em>Settings → Deploy keys → Add deploy key</em>)
              </>
            ) : null}
            :
          </p>
          <div className="reveal">
            <code className="mono">{project.git_public_key}</code>
            <Can role="admin">
              <button
                className="btn btn--secondary"
                type="button"
                onClick={() => navigator.clipboard.writeText(project.git_public_key!).then(() => setCopied(true))}
              >
                <Copy size={14} aria-hidden="true" />
                {copied ? "Copied" : "Copy"}
              </button>
            </Can>
            <Can role="admin">
              <button className="btn btn--ghost" type="button" onClick={() => void regenerate()}>
                <RefreshCw size={14} aria-hidden="true" />
                New key
              </button>
            </Can>
          </div>
        </div>
      )}
      {editing && (
        <AccessEditor
          project={project}
          onCancel={() => setEditing(false)}
          onDone={() => {
            setEditing(false);
            setResult(null);
            onChanged();
          }}
        />
      )}
      <ErrorBanner error={error} />
    </div>
  );
}
