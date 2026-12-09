import { useState, type FormEvent } from "react";
import { api, type GitAuth, type Project } from "../../api";
import { ErrorBanner, Field } from "../../components/ui";
import { AccessFields } from "./AccessFields";

export function NewProjectForm({ onDone }: { onDone: (p: Project) => void }) {
  const [form, setForm] = useState({ name: "", git_url: "", subdir: "" });
  const [mode, setMode] = useState<GitAuth>("none");
  const [token, setToken] = useState("");
  const [username, setUsername] = useState("");
  const [error, setError] = useState<unknown>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      onDone(
        await api.createProject({
          ...form,
          git_auth: mode,
          ...(mode === "token" ? { git_token: token, git_username: username } : {}),
        }),
      );
    } catch (err) {
      setError(err);
    }
  }
  return (
    <form className="panel form-grid" onSubmit={submit} aria-label="New project">
      <Field label="Name" hint="Lowercase, e.g. marketing-analytics">
        <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
      </Field>
      <Field label="Git repository" hint="https://… or git@… URL">
        <input
          className="mono"
          value={form.git_url}
          onChange={(e) => setForm({ ...form, git_url: e.target.value })}
          required
        />
      </Field>
      <Field label="Folder with dbt_project.yml" hint="Leave empty for the repository root">
        <input className="mono" value={form.subdir} onChange={(e) => setForm({ ...form, subdir: e.target.value })} />
      </Field>
      <AccessFields
        mode={mode}
        setMode={setMode}
        token={token}
        setToken={setToken}
        username={username}
        setUsername={setUsername}
        tokenSet={false}
      />
      <div className="form-actions form-grid__wide">
        <button className="btn btn--primary" type="submit">
          Create project
        </button>
      </div>
      <div className="form-grid__wide">
        <ErrorBanner error={error} />
      </div>
    </form>
  );
}
