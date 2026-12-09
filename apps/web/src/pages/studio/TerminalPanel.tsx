// The Studio terminal: dbt commands on your working copy, in your schema, with their output as it comes.
import { Hammer, Square, TerminalSquare } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";
import { followEvents } from "../../logstream";
import type { StudioApi, TerminalCommand } from "../../api-studio";
import { AnsiLine } from "../../components/AnsiLine";
import { StatusBadge } from "../../components/StatusBadge";
import { ErrorBanner } from "../../components/ui";

const text = (c: TerminalCommand) => `dbt ${c.command.join(" ")}`;

/** The model a .sql file under models/ defines (dbt names models after their file). */
export function modelOf(path: string): string | null {
  const m = /(^|\/)models\/(?:.*\/)?([^/]+)\.sql$/.exec(path);
  return m ? m[2] : null;
}

export function TerminalPanel({
  client,
  path,
  branch,
  schema,
}: {
  client: StudioApi;
  path: string;
  branch: string;
  schema: string;
}) {
  const [history, setHistory] = useState<TerminalCommand[]>([]);
  const [current, setCurrent] = useState<TerminalCommand | null>(null);
  const [lines, setLines] = useState<string[]>([]);
  const [input, setInput] = useState("");
  const [step, setStep] = useState(-1); // position in the history while walking it with Up/Down
  const [error, setError] = useState<unknown>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const stop = useRef<AbortController | null>(null);
  const running = current?.status === "running";

  const follow = useCallback(
    (cmd: TerminalCommand) => {
      stop.current?.abort();
      const ctrl = new AbortController();
      stop.current = ctrl;
      setCurrent(cmd);
      setLines([]);
      const buffer: string[] = [];
      let raf = 0;
      const flush = () => {
        raf = 0;
        const batch = buffer.splice(0);
        if (batch.length) setLines((prev) => prev.concat(batch));
      };
      followEvents(
        client.commandLogsUrl(cmd.id),
        (line) => {
          buffer.push(line);
          if (!raf) raf = requestAnimationFrame(flush);
        },
        ctrl.signal,
      )
        .then(async () => {
          flush();
          const done = await client.command(cmd.id);
          if (!ctrl.signal.aborted) {
            setCurrent(done);
            setHistory((h) => h.map((c) => (c.id === done.id ? done : c)));
          }
        })
        .catch((err) => {
          if (!ctrl.signal.aborted) setError(err);
        });
    },
    [client],
  );

  useEffect(() => {
    client.commands().then((list) => {
      setHistory(list);
      if (list[0]) follow(list[0]);
    }, setError);
    return () => stop.current?.abort();
  }, [client, follow]);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [lines]);

  const run = async (line: string) => {
    if (!line.trim() || running) return;
    setError(null);
    try {
      const cmd = await client.runCommand(line);
      setHistory((h) => [cmd, ...h]);
      setInput("");
      setStep(-1);
      follow(cmd);
    } catch (err) {
      setError(err);
    }
  };

  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.preventDefault();
      void run(input);
    } else if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault();
      const next = Math.max(-1, Math.min(history.length - 1, step + (e.key === "ArrowUp" ? 1 : -1)));
      setStep(next);
      setInput(next === -1 ? "" : text(history[next]));
    }
  };

  const model = modelOf(path);
  return (
    <div className="terminal">
      <div className="terminal__bar">
        <span className="muted small">
          Runs on <span className="mono">{branch}</span> in schema <span className="mono">{schema}</span>, in its own
          container. dbt commands only; they are recorded, so do not type secrets.
        </span>
        {model && (
          <button
            type="button"
            className="btn btn--ghost"
            disabled={running}
            onClick={() => void run(`dbt build -s ${model}`)}
            title={`dbt build -s ${model}`}
          >
            <Hammer size={14} aria-hidden="true" /> Build this model
          </button>
        )}
      </div>
      <ErrorBanner error={error} />
      <div className="terminal__prompt">
        <TerminalSquare size={14} aria-hidden="true" />
        <input
          className="input mono"
          aria-label="dbt command"
          placeholder="dbt build -s my_model+   (Enter runs, ↑ ↓ history)"
          value={input}
          disabled={running}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={onKey}
          spellCheck={false}
          autoComplete="off"
        />
        {running && (
          <button type="button" className="btn btn--secondary" onClick={() => void client.cancelCommand(current.id)}>
            <Square size={12} aria-hidden="true" /> Cancel
          </button>
        )}
      </div>
      {current && (
        <div className="terminal__status small">
          <span className="mono">{text(current)}</span>
          <StatusBadge status={current.status} />
          {current.error && current.status === "failed" && <span className="muted">{current.error}</span>}
        </div>
      )}
      <div className="log terminal__log" ref={logRef} tabIndex={0} aria-label="Command output">
        {lines.length === 0 && !current && <span className="muted">No commands yet. Try dbt build.</span>}
        {lines.map((l, i) => (
          <AnsiLine key={i} text={l} />
        ))}
      </div>
    </div>
  );
}
