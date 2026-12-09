// Above the editor: the open file, and what can be done with it.
import { Pencil, Play, Save, Trash2 } from "lucide-react";
import type { Action } from "./OutputPanel";

interface Props {
  path: string; // "" = the scratch query
  dirty: boolean;
  running: boolean;
  onRename: () => void;
  onDelete: () => void;
  onSave: () => void;
  onRun: (what: Action) => void;
}

export function EditorBar({ path, dirty, running, onRename, onDelete, onSave, onRun }: Props) {
  return (
    <div className="studio__pane-head">
      <span className="mono small studio__path" title={path || "Scratch query (not saved in the repository)"}>
        {path || "Scratch query"} {dirty && <span className="muted">· edited</span>}
      </span>
      <div className="form-actions">
        {path && (
          <>
            <button
              className="btn btn--ghost btn--icon"
              type="button"
              title="Rename"
              aria-label="Rename file"
              onClick={onRename}
            >
              <Pencil size={14} aria-hidden="true" />
            </button>
            <button
              className="btn btn--ghost btn--icon"
              type="button"
              title="Delete"
              aria-label="Delete file"
              onClick={onDelete}
            >
              <Trash2 size={14} aria-hidden="true" />
            </button>
            <button className="btn btn--secondary" type="button" disabled={!dirty} onClick={onSave}>
              <Save size={14} aria-hidden="true" /> Save
            </button>
          </>
        )}
        <button className="btn btn--secondary" type="button" disabled={running} onClick={() => onRun("compile")}>
          Compile
        </button>
        <button className="btn btn--primary" type="button" disabled={running} onClick={() => onRun("preview")}>
          <Play size={14} aria-hidden="true" /> Preview
        </button>
      </div>
    </div>
  );
}
