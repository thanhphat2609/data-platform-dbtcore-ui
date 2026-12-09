import { Plus, Trash2 } from "lucide-react";
import type { TaskSpec } from "../../api";
import { DagGraph } from "../../components/DagGraph";
import { parseSteps, stepsToText } from "../../format";

/** A task while it is edited: the command stays text until the form is saved. */
export interface TaskDraft {
  key: string;
  command: string;
  depends_on: string[];
  retries: number;
  retry_delay_seconds: number;
}

export const toDrafts = (tasks: TaskSpec[]): TaskDraft[] =>
  tasks.map((t) => ({ ...t, command: stepsToText([t.command]) }));

export const fromDrafts = (drafts: TaskDraft[]): TaskSpec[] =>
  drafts.map((d) => ({ ...d, key: d.key.trim(), command: parseSteps(d.command)[0] ?? [] }));

function freeKey(drafts: TaskDraft[]): string {
  for (let i = drafts.length + 1; ; i++) if (!drafts.some((d) => d.key === `task-${i}`)) return `task-${i}`;
}

/** Edit a job's tasks: each is one dbt command that starts once the tasks it runs after succeed. */
export function TaskEditor({ tasks, onChange }: { tasks: TaskDraft[]; onChange: (tasks: TaskDraft[]) => void }) {
  const update = (i: number, patch: Partial<TaskDraft>) => {
    const old = tasks[i].key;
    onChange(
      tasks.map((t, j) => {
        if (j === i) return { ...t, ...patch };
        // A renamed task stays a dependency of the tasks that wait for it.
        if (patch.key !== undefined) return { ...t, depends_on: t.depends_on.map((d) => (d === old ? patch.key! : d)) };
        return t;
      }),
    );
  };
  const remove = (i: number) =>
    onChange(
      tasks
        .filter((_, j) => j !== i)
        .map((t) => ({ ...t, depends_on: t.depends_on.filter((d) => d !== tasks[i].key) })),
    );
  const add = () => {
    const last = tasks[tasks.length - 1];
    const draft = { key: freeKey(tasks), command: "build", depends_on: last ? [last.key] : [], retries: 0 };
    onChange([...tasks, { ...draft, retry_delay_seconds: 30 }]);
  };
  const toggleDep = (i: number, key: string) => {
    const deps = tasks[i].depends_on;
    update(i, { depends_on: deps.includes(key) ? deps.filter((d) => d !== key) : [...deps, key] });
  };

  return (
    <div className="tasks">
      <ol className="tasks__list">
        {tasks.map((t, i) => (
          <li key={i} className="task-row">
            <input
              className="mono task-row__key"
              value={t.key}
              aria-label={`Task ${i + 1} name`}
              onChange={(e) => update(i, { key: e.target.value })}
              required
            />
            <div className="task-row__command">
              <span className="muted mono" aria-hidden="true">
                dbt
              </span>
              <input
                className="mono"
                value={t.command}
                aria-label={`Task ${t.key} dbt command`}
                onChange={(e) => update(i, { command: e.target.value })}
                required
              />
            </div>
            <fieldset className="task-row__deps">
              <legend className="muted small">Runs after</legend>
              {tasks.filter((o) => o.key !== t.key).length === 0 && <span className="muted small">Nothing</span>}
              {tasks
                .filter((o) => o.key !== t.key)
                .map((o) => (
                  <label key={o.key} className="chip">
                    <input
                      type="checkbox"
                      checked={t.depends_on.includes(o.key)}
                      onChange={() => toggleDep(i, o.key)}
                    />
                    {o.key}
                  </label>
                ))}
            </fieldset>
            <label className="task-row__retries small">
              Retries
              <select
                value={t.retries}
                aria-label={`Retries of task ${t.key}`}
                onChange={(e) => update(i, { retries: Number(e.target.value) })}
              >
                {[0, 1, 2, 3].map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </label>
            <button
              className="btn btn--icon"
              type="button"
              aria-label={`Remove task ${t.key}`}
              onClick={() => remove(i)}
              disabled={tasks.length === 1}
            >
              <Trash2 size={14} aria-hidden="true" />
            </button>
          </li>
        ))}
      </ol>
      <button className="btn btn--secondary" type="button" onClick={add}>
        <Plus size={14} aria-hidden="true" />
        Add task
      </button>
      {tasks.length > 1 && (
        <DagGraph
          label="Task graph preview"
          nodes={tasks.map((t) => ({ id: t.key, label: t.key, detail: `dbt ${t.command}`, dependsOn: t.depends_on }))}
        />
      )}
    </div>
  );
}
