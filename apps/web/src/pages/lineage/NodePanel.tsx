import { useAuth } from "../../auth";
import { Play, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, type LineageNode } from "../../api";
import { ResultBadge } from "../../components/ResultBadge";
import { ErrorBanner, useLoad } from "../../components/ui";
import { ago } from "../../format";

/** Details of one lineage node: what it is, its columns and tests, its code and recent results. */
export function NodePanel({
  envId,
  nodeId,
  names,
  onSelect,
  onRun,
  onClose,
}: {
  envId: string;
  nodeId: string;
  names: Map<string, LineageNode>;
  onSelect: (id: string) => void;
  onRun: (selector: string) => void;
  onClose: () => void;
}) {
  const { can } = useAuth();
  const detail = useLoad(() => api.lineageNode(envId, nodeId), [envId, nodeId]);
  const [compiled, setCompiled] = useState(false);
  const d = detail.data;
  const link = (id: string) => (
    <button key={id} type="button" className="chip" onClick={() => onSelect(id)}>
      {names.get(id)?.name ?? id}
    </button>
  );
  return (
    <section className="panel node-panel" aria-labelledby="node-title">
      <header className="node-panel__header">
        <div>
          <h2 id="node-title" className="mono">
            {names.get(nodeId)?.name ?? nodeId}
          </h2>
          {d && (
            <p className="muted small">
              {d.node.resource_type}
              {d.node.materialized && ` · ${d.node.materialized}`} · <span className="mono">{d.path}</span>
              {d.relation && (
                <>
                  {" "}
                  · <span className="mono">{d.relation}</span>
                </>
              )}
            </p>
          )}
        </div>
        <div className="node-panel__actions">
          {can("developer") && d && ["model", "seed", "snapshot"].includes(d.node.resource_type) && (
            <>
              <button className="btn btn--secondary" type="button" onClick={() => onRun(d.node.name)}>
                <Play size={14} aria-hidden="true" /> Build
              </button>
              <button className="btn btn--secondary" type="button" onClick={() => onRun(`+${d.node.name}`)}>
                <Play size={14} aria-hidden="true" /> Build with upstream
              </button>
            </>
          )}
          <button className="btn btn--icon" type="button" aria-label="Close details" onClick={onClose}>
            <X size={14} aria-hidden="true" />
          </button>
        </div>
      </header>
      <ErrorBanner error={detail.error} />
      {d && (
        <div className="node-panel__body">
          <div>
            {d.description && <p>{d.description}</p>}
            <dl className="meta meta--compact">
              <div>
                <dt>Last result</dt>
                <dd>
                  <ResultBadge status={d.node.last?.status} />
                  {d.node.last && (
                    <span className="muted small">
                      {" "}
                      {d.node.last.execution_time}s ·{" "}
                      <Link to={`/runs/${d.node.last.run_id}`}>run {d.node.last.run_id}</Link>
                      {d.node.last.finished_at && ` · ${ago(d.node.last.finished_at)}`}
                    </span>
                  )}
                </dd>
              </div>
              <div>
                <dt>Upstream</dt>
                <dd className="chips">
                  {d.parents.length ? d.parents.map(link) : <span className="muted">None</span>}
                </dd>
              </div>
              <div>
                <dt>Downstream</dt>
                <dd className="chips">
                  {d.children.length ? d.children.map(link) : <span className="muted">None</span>}
                </dd>
              </div>
            </dl>
            {d.tests.length > 0 && (
              <>
                <h3 className="section-title">Tests</h3>
                <ul className="plain-list">
                  {d.tests.map((t) => (
                    <li key={t.id}>
                      <ResultBadge status={t.last?.status} /> <span className="mono">{t.test_name ?? t.name}</span>
                      {t.column_name && <span className="muted"> on {t.column_name}</span>}
                      {t.last?.failures ? <span className="muted"> · {t.last.failures} failing rows</span> : null}
                    </li>
                  ))}
                </ul>
              </>
            )}
            {d.columns.length > 0 && (
              <>
                <h3 className="section-title">Columns</h3>
                <table className="table table--compact">
                  <thead>
                    <tr>
                      <th>Column</th>
                      <th>Type</th>
                      <th>Description</th>
                      <th>Tests</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.columns.map((c) => (
                      <tr key={c.name}>
                        <td className="mono">{c.name}</td>
                        <td className="mono muted">{c.data_type ?? "—"}</td>
                        <td>{c.description || <span className="muted">—</span>}</td>
                        <td>{c.tests.length || ""}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
            {d.history.length > 0 && (
              <>
                <h3 className="section-title">Recent results</h3>
                <ul className="history">
                  {d.history.map((h) => (
                    <li key={h.run_id}>
                      <Link to={`/runs/${h.run_id}`} className="plain-link" title={`run ${h.run_id}`}>
                        <ResultBadge status={h.status} />
                        <span className="muted small">
                          {h.execution_time}s · {ago(h.created_at)}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
          {(d.raw_code || d.compiled_code) && (
            <div className="node-panel__code">
              <div className="segmented" role="group" aria-label="Code">
                <button type="button" aria-pressed={!compiled} onClick={() => setCompiled(false)}>
                  Source
                </button>
                <button
                  type="button"
                  aria-pressed={compiled}
                  onClick={() => setCompiled(true)}
                  disabled={!d.compiled_code}
                >
                  Compiled
                </button>
              </div>
              <pre className="code">{compiled ? d.compiled_code : d.raw_code}</pre>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
