// The Studio's dbt command line: the prompt at the bottom of the window, and the output of the last command.
import { Square, TerminalSquare } from "lucide-react";
import { LogView } from "../../components/LogView";
import { StatusBadge } from "../../components/StatusBadge";
import { ErrorBanner } from "../../components/ui";
import type { Terminal } from "./useTerminal";

export function CommandOutput({ terminal }: { terminal: Terminal }) {
  const { current, lines, error } = terminal;
  return (
    <div className="terminal">
      <ErrorBanner error={error} />
      {current ? (
        <>
          <div className="terminal__status small">
            <StatusBadge status={current.status} />
            <span className="mono">dbt {current.command.join(" ")}</span>
            {current.error && current.status === "failed" && <span className="muted">{current.error}</span>}
          </div>
          <LogView lines={lines} label="Command output" className="terminal__log" />
        </>
      ) : (
        <p className="muted small">
          No commands yet. Type one at the bottom, such as <code>dbt build</code>. Each command runs in its own
          container and is recorded, so do not type secrets.
        </p>
      )}
    </div>
  );
}

/** Always in view. Enter runs, Up and Down walk through earlier commands. */
export function CommandBar({ terminal, branch, schema }: { terminal: Terminal; branch: string; schema: string }) {
  const { input, setInput, onKey, running, cancel } = terminal;
  return (
    <div className="command-bar">
      <TerminalSquare size={15} aria-hidden="true" />
      <input
        className="mono"
        aria-label="dbt command"
        placeholder="dbt build -s my_model+"
        title="dbt commands only. Enter runs, Up and Down show earlier commands"
        value={input}
        disabled={running}
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={onKey}
        spellCheck={false}
        autoComplete="off"
      />
      {running && (
        <button type="button" className="btn btn--secondary" onClick={cancel}>
          <Square size={12} aria-hidden="true" /> Cancel
        </button>
      )}
      <span className="muted small command-bar__where">
        <span className="mono">{branch}</span> in schema <span className="mono">{schema}</span>
      </span>
    </div>
  );
}
