// Open a branch in the Studio: a new branch from another one, or an existing branch; plus the
// environment whose connection compile and preview use, and the person's own schema.
import { GitBranch } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import type { Environment } from "../../api";
import type { Branches, OpenWorkspace, Workspace } from "../../api-studio";
import { ErrorBanner, Field } from "../../components/ui";

interface Props {
  workspace: Workspace;
  environments: Environment[];
  loadBranches: () => Promise<Branches>;
  suggested: string; // a name for a new branch
  onOpen: (body: OpenWorkspace) => Promise<void>;
  onCancel?: () => void;
}

export function BranchForm({ workspace, environments, loadBranches, suggested, onOpen, onCancel }: Props) {
  const [branches, setBranches] = useState<Branches | null>(null);
  const [mode, setMode] = useState<"new" | "existing">("new");
  const [name, setName] = useState(suggested);
  const [from, setFrom] = useState("");
  const [existing, setExisting] = useState("");
  const [envId, setEnvId] = useState(workspace.environment_id ?? environments[0]?.id ?? "");
  const [schema, setSchema] = useState(workspace.dev_schema);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    loadBranches().then((b) => {
      setBranches(b);
      setFrom(b.default ?? b.branches[0] ?? "");
      setExisting(b.branches.find((x) => !b.protected.includes(x)) ?? b.branches[0] ?? "");
    }, setError);
  }, [loadBranches]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const target = mode === "new" ? { branch: name.trim(), create_from: from } : { branch: existing };
    try {
      await onOpen({ ...target, environment_id: envId || null, dev_schema: schema.trim() || null });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="card studio-open" onSubmit={submit} aria-label="Open a branch">
      <h2>{workspace.open ? "Switch branch" : "Start working"}</h2>
      <p className="muted small">
        The Studio keeps your own copy of the repository on the server. Edits stay on your branch until you commit; each
        commit is pushed at once. Branches that environments deploy from are read-only here.
      </p>
      <div className="segmented" role="group" aria-label="New or existing branch">
        {(["new", "existing"] as const).map((m) => (
          <button key={m} type="button" aria-pressed={mode === m} onClick={() => setMode(m)}>
            {m === "new" ? "New branch" : "Existing branch"}
          </button>
        ))}
      </div>
      <div className="studio-open__grid">
        {mode === "new" ? (
          <>
            <Field label="Branch name">
              <input className="mono" value={name} onChange={(e) => setName(e.target.value)} required />
            </Field>
            <Field label="Start from">
              <select value={from} onChange={(e) => setFrom(e.target.value)}>
                {branches?.branches.map((b) => (
                  <option key={b}>{b}</option>
                ))}
              </select>
            </Field>
          </>
        ) : (
          <Field
            label="Branch"
            hint={branches?.protected.includes(existing) ? "Read-only: an environment deploys from it" : undefined}
          >
            <select value={existing} onChange={(e) => setExisting(e.target.value)}>
              {branches?.branches.map((b) => (
                <option key={b}>{b}</option>
              ))}
            </select>
          </Field>
        )}
        <Field label="Connection from environment" hint="Compile and preview use its warehouse connection">
          <select value={envId} onChange={(e) => setEnvId(e.target.value)}>
            <option value="">None yet</option>
            {environments.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name} ({e.connection_name})
              </option>
            ))}
          </select>
        </Field>
        <Field label="Your schema" hint="Where your previews and builds go, apart from everyone else's">
          <input className="mono" value={schema} onChange={(e) => setSchema(e.target.value)} />
        </Field>
      </div>
      <ErrorBanner error={error} />
      <div className="form-actions">
        {onCancel && (
          <button type="button" className="btn btn--ghost" onClick={onCancel}>
            Cancel
          </button>
        )}
        <button type="submit" className="btn btn--primary" disabled={busy || !branches}>
          <GitBranch size={14} aria-hidden="true" />
          {busy ? "Opening…" : mode === "new" ? "Create branch" : "Open branch"}
        </button>
      </div>
    </form>
  );
}
