// The state of the Studio terminal: dbt commands on your working copy, with their output as it comes.
import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";
import { followEvents } from "../../logstream";
import type { StudioApi, TerminalCommand } from "../../api-studio";

const text = (c: TerminalCommand) => `dbt ${c.command.join(" ")}`;

/** The model a .sql file under models/ defines (dbt names models after their file). */
export function modelOf(path: string): string | null {
  const m = /(^|\/)models\/(?:.*\/)?([^/]+)\.sql$/.exec(path);
  return m ? m[2] : null;
}

/** One terminal per working copy: its commands, the output of the shown one, and the prompt's text. */
export function useTerminal(client: StudioApi | null) {
  const [history, setHistory] = useState<TerminalCommand[]>([]);
  const [current, setCurrent] = useState<TerminalCommand | null>(null);
  const [lines, setLines] = useState<string[]>([]);
  const [input, setInput] = useState("");
  const [step, setStep] = useState(-1); // position in the history while walking it with Up/Down
  const [error, setError] = useState<unknown>(null);
  const stop = useRef<AbortController | null>(null);
  const running = current?.status === "running";

  const follow = useCallback(
    (cmd: TerminalCommand) => {
      if (!client) return;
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
    setCurrent(null);
    setHistory([]);
    setLines([]);
    if (!client) return;
    client.commands().then((list) => {
      setHistory(list);
      if (list[0]) follow(list[0]);
    }, setError);
    return () => stop.current?.abort();
  }, [client, follow]);

  const run = async (line: string) => {
    if (!client || !line.trim() || running) return;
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

  const cancel = () => client && current && void client.cancelCommand(current.id);
  return { current, lines, input, setInput, onKey, run, cancel, error, running };
}
export type Terminal = ReturnType<typeof useTerminal>;
