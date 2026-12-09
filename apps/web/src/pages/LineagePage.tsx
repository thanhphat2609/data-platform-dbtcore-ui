import { Can } from "../auth";
import { FileSearch, Network, Play, SearchX } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, type LineageNode } from "../api";
import { DagGraph } from "../components/DagGraph";
import { nodeTone, ResultBadge } from "../components/ResultBadge";
import { Empty, ErrorBanner, Field, Loading, PageHeader, useLoad } from "../components/ui";
import { ago } from "../format";
import { useProject } from "../project";
import { NodePanel } from "./lineage/NodePanel";
import { selectNodes } from "./lineage/select";

const MAX_SHOWN = 400; // beyond this, ask for a narrower selector instead of drawing everything

function TestCounts({ n }: { n: LineageNode }) {
  if (!n.tests.total) return null;
  const parts = [`${n.tests.passed}/${n.tests.total} tests`];
  if (n.tests.failed) parts.push(`${n.tests.failed} failing`);
  return <span className={`dag__tests${n.tests.failed ? " dag__tests--failed" : ""}`}>{parts.join(" · ")}</span>;
}

/** The dbt DAG of an environment, from its latest artifacts, with each node's latest result. */
export function LineagePage() {
  const navigate = useNavigate();
  const { projects, error: projectsError, project } = useProject();
  const [params, setParams] = useSearchParams();
  const envs = (project ? [project] : (projects ?? [])).flatMap((p) =>
    p.environments.map((e) => ({ ...e, projectName: p.name })),
  );
  const envId = envs.some((e) => e.id === params.get("env")) ? params.get("env")! : (envs[0]?.id ?? "");
  const [selector, setSelector] = useState(params.get("select") ?? "");
  const [selected, setSelected] = useState<string | null>(params.get("node"));
  const [error, setError] = useState<unknown>(null);
  const lineage = useLoad(() => (envId ? api.lineage(envId) : Promise.resolve(null)), [envId]);
  const nodes = useMemo(() => lineage.data?.nodes ?? [], [lineage.data]);
  const byId = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);
  const shown = useMemo(() => selectNodes(nodes, selector), [nodes, selector]);

  const update = (next: Record<string, string | null>) => {
    const p = new URLSearchParams(params);
    for (const [k, v] of Object.entries(next))
      if (v) p.set(k, v);
      else p.delete(k);
    setParams(p, { replace: true });
  };
  const select = (id: string | null) => {
    setSelected(id);
    update({ node: id });
  };
  const run = (sel: string) =>
    api
      .triggerRun(envId, [sel.trim() ? ["build", "-s", ...sel.trim().split(/\s+/)] : ["build"]])
      .then((r) => navigate(`/runs/${r.id}`), setError);
  const parse = () => api.triggerRun(envId, [["parse"]]).then((r) => navigate(`/runs/${r.id}`), setError);

  const graphNodes = nodes
    .filter((n) => shown.has(n.id))
    .map((n) => ({
      id: n.id,
      label: n.name,
      detail: n.id,
      dependsOn: n.depends_on.filter((d) => shown.has(d)),
      tone: nodeTone(n),
      badge: (
        <span className="dag__meta">
          <ResultBadge status={n.last?.status} />
          <TestCounts n={n} />
        </span>
      ),
    }));
  const l = lineage.data;
  return (
    <>
      <PageHeader title="Lineage" />
      <p className="lead">
        The models, seeds, snapshots and sources of an environment and how they depend on each other, from its latest
        dbt artifacts. Each shows its latest result and tests; select one for its columns, code and history.
      </p>
      <div className="lineage-toolbar">
        <Field label="Environment">
          <select value={envId} onChange={(e) => update({ env: e.target.value, node: null })}>
            {envs.map((e) => (
              <option key={e.id} value={e.id}>
                {e.projectName} / {e.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Select" hint="Like dbt: +customers, stg_orders+, tag:daily, type:seed, stg_*">
          <input
            className="mono"
            value={selector}
            placeholder="all nodes"
            onChange={(e) => {
              setSelector(e.target.value);
              update({ select: e.target.value });
            }}
          />
        </Field>
        <Can role="developer">
          <button
            className="btn btn--primary"
            type="button"
            disabled={!envId || !l?.run_id}
            onClick={() => run(selector)}
          >
            <Play size={14} aria-hidden="true" />
            {selector.trim() ? "Build selection" : "Build all"}
          </button>
        </Can>
      </div>
      <ErrorBanner error={lineage.error} onRetry={lineage.reload} />
      <ErrorBanner error={projectsError ?? error} />
      {(lineage.loading || (!projects && !projectsError)) && <Loading what="the lineage" />}
      {projects && envs.length === 0 && (
        <Empty
          icon={Network}
          title="No environments yet"
          action={
            <Link className="btn btn--secondary" to="/projects">
              Go to Projects
            </Link>
          }
        >
          Lineage comes from an environment&apos;s dbt artifacts: add a project and an environment first.
        </Empty>
      )}
      {l && !l.run_id && (
        <Empty
          icon={Network}
          title="No dbt artifacts for this environment yet"
          action={
            <Can role="developer">
              <button className="btn btn--secondary" type="button" onClick={parse}>
                <FileSearch size={14} aria-hidden="true" /> Parse the project
              </button>
            </Can>
          }
        >
          Any run writes them. Parsing takes a few seconds and touches no data.
        </Empty>
      )}
      {l?.run_id && (
        <>
          <p className="muted small">
            {shown.size} of {nodes.length} nodes · manifest from <Link to={`/runs/${l.run_id}`}>run {l.run_id}</Link>
            {l.generated_at && `, generated ${ago(l.generated_at)}`}
            {l.dbt_version && ` · dbt ${l.dbt_version}`}
          </p>
          {shown.size > MAX_SHOWN ? (
            <Empty icon={Network} title={`${shown.size} nodes match`}>
              Narrow the selector to draw the graph.
            </Empty>
          ) : shown.size === 0 ? (
            <Empty
              icon={SearchX}
              title={`No node matches “${selector}”`}
              action={
                <button
                  className="btn btn--secondary"
                  type="button"
                  onClick={() => (setSelector(""), update({ select: null }))}
                >
                  Show all nodes
                </button>
              }
            />
          ) : (
            <DagGraph
              nodes={graphNodes}
              label="Lineage graph. Select a node for its details."
              selected={selected}
              onSelect={select}
            />
          )}
          {selected && byId.has(selected) && (
            <NodePanel
              envId={envId}
              nodeId={selected}
              names={byId}
              onSelect={select}
              onRun={run}
              onClose={() => select(null)}
            />
          )}
        </>
      )}
    </>
  );
}
