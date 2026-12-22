// The steps of a run: each opens to its own log. "Full log" shows every line in the order it came.
import { ChevronRight } from "lucide-react";
import { useMemo, useState } from "react";
import type { Run } from "../../api";
import { LogView } from "../../components/LogView";
import { StatusBadge } from "../../components/StatusBadge";
import { opensItself, PREPARE, stepsOf } from "./steps";

interface Props {
  run: Run;
  lines: string[];
  /** Steps the reader opened or closed; the others decide for themselves. */
  toggled: Record<string, boolean>;
  onToggle: (key: string, open: boolean) => void;
}

export function RunSteps({ run, lines, toggled, onToggle }: Props) {
  const [full, setFull] = useState(false);
  const steps = useMemo(() => stepsOf(run, lines), [run, lines]);
  return (
    <section aria-label="Steps">
      <div className="steps__head">
        <h2>Steps</h2>
        <div className="segmented" role="group" aria-label="Show the log">
          <button type="button" aria-pressed={!full} onClick={() => setFull(false)}>
            By step
          </button>
          <button type="button" aria-pressed={full} onClick={() => setFull(true)}>
            Full log
          </button>
        </div>
      </div>
      {full ? (
        <LogView lines={lines} label="Full log" />
      ) : (
        <ol className="steps">
          {steps.map((s, i) => {
            const open = toggled[s.key] ?? opensItself(run, s);
            return (
              <li className="step" key={s.key} id={`step-${s.key.trim()}`}>
                <button
                  className="step__head"
                  type="button"
                  aria-expanded={open}
                  aria-controls={`step-log-${i}`}
                  onClick={() => onToggle(s.key, !open)}
                >
                  <ChevronRight className="step__arrow" size={16} aria-hidden="true" />
                  <StatusBadge status={s.status} />
                  <span className={`step__title${s.key === PREPARE ? "" : " mono"}`}>{s.title}</span>
                  {run.tasks.length > 1 && s.key !== PREPARE && <span className="muted step__name">{s.key}</span>}
                  {s.note && <span className="muted small step__note">{s.note}</span>}
                  <span className="mono muted step__time">{s.time}</span>
                </button>
                <div id={`step-log-${i}`} hidden={!open}>
                  {open &&
                    (s.lines.length ? (
                      <LogView lines={s.lines} label={`Log of ${s.title}`} className="log--step" />
                    ) : (
                      <p className="muted small step__empty">Nothing was written.</p>
                    ))}
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
