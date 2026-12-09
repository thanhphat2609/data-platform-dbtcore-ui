// What compile and preview returned: the rows, the compiled SQL, or dbt's errors.
import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import type { DbtOutput } from "../../api-studio";

export type Action = "compile" | "preview";

function cell(value: unknown): string {
  if (value === null || value === undefined) return "null";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

export function OutputPanel({
  output,
  running,
  action,
}: {
  output: DbtOutput | null;
  running: boolean;
  action: Action;
}) {
  if (running)
    return (
      <div className="studio-output__status" role="status">
        <Loader2 size={14} className="spin" aria-hidden="true" />
        {action === "preview" ? "Running the query…" : "Compiling…"} dbt starts in its own container, which can take a
        few seconds.
      </div>
    );
  if (!output)
    return (
      <p className="muted small studio-output__status">
        Compile shows the SQL dbt would run; Preview runs it and shows the first rows (Ctrl+Enter).
      </p>
    );
  if (!output.ok)
    return (
      <div className="studio-output__errors">
        <div className="studio-output__status text-failed">
          <AlertCircle size={14} aria-hidden="true" /> {action === "preview" ? "Preview" : "Compile"} failed
        </div>
        {output.errors.map((e) => (
          <pre key={e} className="code">
            {e}
          </pre>
        ))}
        {output.log.length > 0 && (
          <details>
            <summary className="small">dbt output</summary>
            <pre className="code">{output.log.join("\n")}</pre>
          </details>
        )}
      </div>
    );
  if (action === "compile")
    return (
      <>
        <div className="studio-output__status">
          <CheckCircle2 size={14} aria-hidden="true" /> Compiled
        </div>
        <pre className="code studio-output__sql">{output.compiled}</pre>
      </>
    );
  return (
    <>
      <div className="studio-output__status">
        <CheckCircle2 size={14} aria-hidden="true" /> {output.rows.length} row{output.rows.length === 1 ? "" : "s"}
        {output.columns.length > 0 && ` · ${output.columns.length} columns`}
      </div>
      {output.columns.length > 0 ? (
        <div className="studio-output__table">
          <table className="table table--compact">
            <thead>
              <tr>
                {output.columns.map((c) => (
                  <th key={c} className="mono">
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {output.rows.map((row, i) => (
                <tr key={i}>
                  {row.map((v, j) => (
                    <td key={j} className={`mono${v === null ? " muted" : ""}`}>
                      {cell(v)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="muted small">The query returned no rows.</p>
      )}
    </>
  );
}
