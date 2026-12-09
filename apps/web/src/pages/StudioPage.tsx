// The Studio: edit a project's files on your own branch, compile and preview models, commit and push.
import { ArrowDownToLine, FilePlus2, GitBranch, Lock, Wand2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { studio, type DbtOutput, type OpenWorkspace, type StudioFile } from "../api-studio";
import { useAuth } from "../auth";
import { Empty, ErrorBanner, PageHeader, useLoad } from "../components/ui";
import { useProject } from "../project";
import { BranchForm } from "./studio/BranchForm";
import { ChangesPanel } from "./studio/ChangesPanel";
import { CodeEditor } from "./studio/CodeEditor";
import { EditorBar } from "./studio/EditorBar";
import { FileTree } from "./studio/FileTree";
import { OutputPanel, type Action } from "./studio/OutputPanel";
import { TerminalPanel } from "./studio/TerminalPanel";

const SCRATCH = ""; // the path of the scratch query, which is not a file
const scratchKey = (projectId: string) => `dbtui.studio.scratch.${projectId}`;

export function StudioPage() {
  const { projects, project: picked } = useProject();
  const { me } = useAuth();
  const project = picked ?? projects?.[0] ?? null;
  const pid = project?.id ?? "";
  const client = useMemo(() => studio(pid), [pid]);
  const ws = useLoad(() => (pid ? client.get() : Promise.resolve(null)), [client]);
  const [files, setFiles] = useState<StudioFile[]>([]);
  const [path, setPath] = useState<string>(SCRATCH);
  const [text, setText] = useState("");
  const [saved, setSaved] = useState("");
  const [output, setOutput] = useState<DbtOutput | null>(null);
  const [action, setAction] = useState<Action>("preview");
  const [running, setRunning] = useState(false);
  const [tab, setTab] = useState<"output" | "terminal" | "changes">("output");
  const [switching, setSwitching] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const w = ws.data;
  const opened = !!w?.open;
  const dirty = text !== saved;

  const loadFiles = useCallback(
    () => (opened ? client.files().then((f) => setFiles(f.files), setError) : Promise.resolve()),
    [client, opened],
  );
  useEffect(() => {
    void loadFiles();
  }, [loadFiles, w?.branch]);
  useEffect(() => {
    const scratch = localStorage.getItem(scratchKey(pid)) ?? "select 1 as hello";
    setPath(SCRATCH);
    setText(scratch);
    setSaved(scratch);
    setOutput(null);
  }, [pid, w?.branch]);

  const showScratch = () => {
    const scratch = localStorage.getItem(scratchKey(pid)) ?? "";
    setPath(SCRATCH);
    setText(scratch);
    setSaved(scratch);
  };
  const guard = () => !dirty || path === SCRATCH || window.confirm(`Leave ${path} without saving your edits?`);
  const open = async (next: string) => {
    if (next === path || !guard()) return;
    setError(null);
    try {
      const content =
        next === SCRATCH ? (localStorage.getItem(scratchKey(pid)) ?? "") : (await client.read(next)).content;
      setPath(next);
      setText(content);
      setSaved(content);
    } catch (err) {
      setError(err);
    }
  };
  const save = async () => {
    if (path === SCRATCH) {
      localStorage.setItem(scratchKey(pid), text);
      setSaved(text);
      return;
    }
    await client.write(path, text);
    setSaved(text);
    void ws.reload();
  };
  const runDbt = async (what: Action) => {
    setError(null);
    setAction(what);
    setTab("output");
    setRunning(true);
    try {
      if (dirty) await save();
      const input = path === SCRATCH ? { sql: text } : { path };
      setOutput(await (what === "compile" ? client.compile(input) : client.preview(input)));
    } catch (err) {
      setOutput(null);
      setError(err);
    } finally {
      setRunning(false);
    }
  };
  const fileAction = async (fn: () => Promise<void>) => {
    setError(null);
    try {
      await fn();
      await Promise.all([loadFiles(), ws.reload()]);
    } catch (err) {
      setError(err);
    }
  };
  const subdir = project?.subdir ? `${project.subdir}/` : "";
  const newFile = () =>
    fileAction(async () => {
      const name = window.prompt("New file (path in the repository)", `${subdir}models/new_model.sql`);
      if (!name || !guard()) return;
      await client.write(name.trim(), "");
      setPath(name.trim());
      setText("");
      setSaved("");
    });
  const rename = () =>
    fileAction(async () => {
      const to = window.prompt(`Rename ${path} to`, path);
      if (!to || to === path || !guard()) return;
      if (dirty) await client.write(path, text);
      await client.move(path, to.trim());
      setPath(to.trim());
      setSaved(text);
    });
  const remove = () =>
    fileAction(async () => {
      if (!window.confirm(`Delete ${path}? You can bring it back by discarding the change before you commit.`)) return;
      await client.remove(path);
      showScratch();
    });
  const openBranch = async (body: OpenWorkspace) => {
    await client.open(body);
    setSwitching(false);
    await ws.reload();
  };
  const pull = () => fileAction(async () => void (await client.pull()));

  const changes = useMemo(() => new Map((w?.status?.changes ?? []).map((c) => [c.path, c.status])), [w]);
  if (!project)
    return (
      <>
        <PageHeader title="Studio" />
        <Empty>
          No projects yet. <Link to="/projects">Add a project</Link> first.
        </Empty>
      </>
    );
  const st = w?.status;
  const suggested = `dev/${(me.user?.email ?? "me").split("@")[0].replace(/[^A-Za-z0-9._-]/g, "-")}`;
  return (
    <>
      <PageHeader title="Studio">
        {opened && (
          <>
            <span
              className="chip studio-branch"
              title={w!.protected ? "Read-only: an environment deploys from it" : undefined}
            >
              {w!.protected ? <Lock size={13} aria-hidden="true" /> : <GitBranch size={13} aria-hidden="true" />}
              <span className="mono">{w!.branch}</span>
              {st && st.ahead > 0 && <span className="muted">↑{st.ahead}</span>}
              {st && st.behind > 0 && <span className="muted">↓{st.behind}</span>}
            </span>
            <button
              className="btn btn--secondary"
              type="button"
              onClick={() => void pull()}
              disabled={!st?.remote_exists}
            >
              <ArrowDownToLine size={14} aria-hidden="true" /> Pull
            </button>
            <button className="btn btn--ghost" type="button" onClick={() => setSwitching((s) => !s)}>
              Switch branch
            </button>
          </>
        )}
      </PageHeader>
      <p className="lead">
        Edit <strong>{project.name}</strong> on your own branch, try models against your schema{" "}
        <span className="mono">{w?.dev_schema}</span>, then commit and open a pull request.
      </p>
      <ErrorBanner error={ws.error ?? error} />
      {w && (!opened || switching) && (
        <BranchForm
          workspace={w}
          environments={project.environments}
          loadBranches={client.branches}
          suggested={suggested}
          onOpen={openBranch}
          onCancel={opened ? () => setSwitching(false) : undefined}
        />
      )}
      {opened && (
        <div className="studio">
          <aside className="studio__files card">
            <div className="studio__pane-head">
              <span className="section-title">Files</span>
              <button
                className="btn btn--ghost btn--icon"
                type="button"
                title="New file"
                aria-label="New file"
                onClick={() => void newFile()}
              >
                <FilePlus2 size={14} aria-hidden="true" />
              </button>
            </div>
            <button
              type="button"
              className={`tree__row studio__scratch${path === SCRATCH ? " tree__row--active" : ""}`}
              onClick={() => void open(SCRATCH)}
            >
              <Wand2 size={14} aria-hidden="true" /> Scratch query
            </button>
            <FileTree
              files={files}
              changes={changes}
              selected={path}
              openByDefault={`${subdir}models`}
              onOpen={(p) => void open(p)}
            />
          </aside>
          <section className="studio__main card">
            <EditorBar
              path={path}
              dirty={dirty}
              running={running}
              onRename={() => void rename()}
              onDelete={() => void remove()}
              onSave={() => void save().catch(setError)}
              onRun={(what) => void runDbt(what)}
            />
            <CodeEditor
              path={path}
              value={text}
              onChange={setText}
              onSave={() => void save().catch(setError)}
              onPreview={() => void runDbt("preview")}
              label={path ? `Editor: ${path}` : "Editor: scratch query"}
            />
            <div className="studio__bottom">
              <div className="segmented" role="group" aria-label="Panel">
                <button type="button" aria-pressed={tab === "output"} onClick={() => setTab("output")}>
                  Results
                </button>
                <button type="button" aria-pressed={tab === "terminal"} onClick={() => setTab("terminal")}>
                  Terminal
                </button>
                <button type="button" aria-pressed={tab === "changes"} onClick={() => setTab("changes")}>
                  Changes{changes.size ? ` (${changes.size})` : ""}
                </button>
              </div>
              {/* Always mounted, so a command's output keeps streaming while another tab is shown. */}
              <div className="studio__tab" hidden={tab !== "terminal"}>
                <TerminalPanel client={client} path={path} branch={w!.branch ?? ""} schema={w!.dev_schema} />
              </div>
              {tab === "output" ? (
                <OutputPanel output={output} running={running} action={action} />
              ) : tab === "terminal" ? null : (
                <ChangesPanel
                  ws={w!}
                  client={client}
                  onChanged={() => void ws.reload()}
                  onDiscarded={() => {
                    void loadFiles();
                    if (path !== SCRATCH)
                      client.read(path).then((f) => (setText(f.content), setSaved(f.content)), showScratch);
                  }}
                />
              )}
            </div>
          </section>
        </div>
      )}
    </>
  );
}
