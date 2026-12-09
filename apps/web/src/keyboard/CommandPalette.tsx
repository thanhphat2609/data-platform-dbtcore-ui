// Ctrl/Cmd+K: jump to a page, run or edit a job, switch project, open a recent run, change the theme.
import { Search } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { Dialog } from "../components/Dialog";
import { ErrorBanner } from "../components/ui";
import { useProject } from "../project";
import { setTheme } from "../theme";
import type { Job, Run } from "../types";
import { buildCommands, matchCommands, type Command } from "./commands";

export function CommandPalette({ onClose, onHelp }: { onClose: () => void; onHelp: () => void }) {
  const navigate = useNavigate();
  const { can, me, signOut } = useAuth();
  const { projects, setProjectId } = useProject();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const [error, setError] = useState<unknown>(null);
  const list = useRef<HTMLUListElement>(null);
  const listId = useId();

  useEffect(() => {
    api.jobs().then(setJobs, setError);
    api.runs("?limit=20").then(setRuns, setError);
  }, []);

  const all = useMemo(
    () =>
      buildCommands({
        can,
        signedIn: me.kind === "user",
        go: (path, intent) => navigate(path, { state: intent }),
        runJob: (job) => api.runJob(job.id).then((r) => navigate(`/runs/${r.id}`)),
        setProject: setProjectId,
        setTheme,
        showHelp: onHelp,
        signOut: () => void signOut(),
        jobs,
        projects: projects ?? [],
        runs,
      }),
    [can, me.kind, navigate, setProjectId, onHelp, signOut, jobs, projects, runs],
  );
  const shown = useMemo(() => matchCommands(all, query), [all, query]);
  useEffect(() => setActive(0), [query]);
  useEffect(() => {
    list.current?.querySelector("[aria-selected='true']")?.scrollIntoView({ block: "nearest" });
  }, [active]);

  const choose = async (cmd: Command | undefined) => {
    if (!cmd) return;
    try {
      await cmd.run();
      onClose();
    } catch (e) {
      setError(e);
    }
  };
  const onKeyDown = (e: React.KeyboardEvent) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (step) {
      e.preventDefault();
      setActive((a) => (a + step + shown.length) % Math.max(shown.length, 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      void choose(shown[active]);
    }
  };

  let lastGroup = "";
  return (
    <Dialog label="Command palette" onClose={onClose} className="palette">
      <div className="palette__search">
        <Search size={16} aria-hidden="true" />
        <input
          role="combobox"
          aria-expanded="true"
          aria-controls={listId}
          aria-activedescendant={shown[active] ? `${listId}-${active}` : undefined}
          aria-label="Search pages, jobs, projects and runs"
          placeholder="Search pages, jobs, projects, runs…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={onKeyDown}
          autoComplete="off"
        />
        <kbd>Esc</kbd>
      </div>
      <ErrorBanner error={error} />
      <ul className="palette__list" id={listId} role="listbox" ref={list} aria-label="Commands">
        {shown.length === 0 && <li className="palette__empty">Nothing matches “{query}”.</li>}
        {shown.map((cmd, i) => {
          const header = cmd.group !== lastGroup ? cmd.group : null;
          lastGroup = cmd.group;
          return [
            header && (
              <li key={`h-${header}`} className="palette__group" role="presentation">
                {header}
              </li>
            ),
            <li
              key={cmd.id}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              className="palette__item"
              onMouseMove={() => setActive(i)}
              onClick={() => void choose(cmd)}
            >
              <cmd.Icon size={14} aria-hidden="true" />
              <span className="palette__label">{cmd.label}</span>
              {cmd.hint && <span className="palette__hint">{cmd.hint}</span>}
            </li>,
          ];
        })}
      </ul>
      <div className="palette__foot muted">
        <kbd>↑</kbd> <kbd>↓</kbd> to move · <kbd>Enter</kbd> to choose · <kbd>?</kbd> all shortcuts
      </div>
    </Dialog>
  );
}
