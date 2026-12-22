// The top of the Studio's left column: the project, your branch, and what to do next with it.
import { ArrowDownToLine, GitBranch, GitCommitHorizontal, Lock } from "lucide-react";
import type { Workspace } from "../../api-studio";

interface Props {
  project: string;
  ws: Workspace;
  changeCount: number;
  onPull: () => void;
  onSwitch: () => void;
  onChanges: () => void;
}

export function GitPane({ project, ws, changeCount, onPull, onSwitch, onChanges }: Props) {
  const st = ws.status;
  return (
    <div className="git-pane">
      <h1 className="git-pane__project">{project}</h1>
      <button
        className="git-pane__branch"
        type="button"
        onClick={onSwitch}
        title={ws.protected ? "Read-only: an environment deploys from it. Switch branch" : "Switch branch"}
      >
        {ws.protected ? <Lock size={14} aria-hidden="true" /> : <GitBranch size={14} aria-hidden="true" />}
        <span className="mono">{ws.branch}</span>
        {st && st.ahead > 0 && <span className="muted">↑{st.ahead}</span>}
        {st && st.behind > 0 && <span className="muted">↓{st.behind}</span>}
      </button>
      <div className="git-pane__actions">
        <button
          className={`btn ${changeCount ? "btn--primary" : "btn--secondary"}`}
          type="button"
          disabled={!changeCount}
          onClick={onChanges}
        >
          <GitCommitHorizontal size={14} aria-hidden="true" />
          {changeCount ? `Commit ${changeCount} change${changeCount === 1 ? "" : "s"}` : "No changes"}
        </button>
        <button
          className="btn btn--secondary"
          type="button"
          onClick={onPull}
          disabled={!st?.remote_exists}
          title={st?.remote_exists ? "Pull" : "This branch is not on the remote yet"}
        >
          <ArrowDownToLine size={14} aria-hidden="true" /> Pull
        </button>
      </div>
    </div>
  );
}
