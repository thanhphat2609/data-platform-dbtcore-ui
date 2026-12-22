import { CheckCircle2, Loader2, Plug, XCircle } from "lucide-react";
import { useState } from "react";
import { api, type ConnectionTestResult } from "../api";
import { AnsiLine } from "../components/AnsiLine";
import { ErrorBanner } from "../components/ui";

/** "Test connection": dbt debug with the stored credentials, shown with the result and dbt's own output. */
export function ConnectionTest({ id, name }: { id: string; name: string }) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ConnectionTestResult | null>(null);
  const [error, setError] = useState<unknown>(null);

  async function run() {
    setBusy(true);
    setResult(null);
    setError(null);
    try {
      setResult(await api.testConnection(id));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card__body connection-test">
      <div className="toolbar__actions">
        <button className="btn btn--secondary" type="button" onClick={run} disabled={busy}>
          {busy ? <Loader2 className="spin" size={14} aria-hidden="true" /> : <Plug size={14} aria-hidden="true" />}
          {busy ? "Testing…" : "Test connection"}
        </button>
        {result && (
          <span className={`badge badge--${result.ok ? "success" : "failed"}`} role="status">
            {result.ok ? <CheckCircle2 size={14} aria-hidden="true" /> : <XCircle size={14} aria-hidden="true" />}
            {result.ok ? "Connected" : "Failed"}
          </span>
        )}
      </div>
      <ErrorBanner error={error} onRetry={run} />
      {result?.hint && <p className="muted">{result.hint}</p>}
      {result && result.output.length > 0 && (
        <div className="log connection-test__output" tabIndex={0} aria-label={`Output of the test of ${name}`}>
          {result.output.map((line, i) => (
            <AnsiLine key={i} text={line} />
          ))}
        </div>
      )}
    </div>
  );
}
