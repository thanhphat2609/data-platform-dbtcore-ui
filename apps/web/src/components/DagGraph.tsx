import type { ReactNode } from "react";
import type { RunStatus, TaskStatus } from "../api";
import { StatusBadge } from "./StatusBadge";

export interface DagNode {
  id: string;
  label: string;
  detail?: string; // e.g. the dbt command
  dependsOn: string[];
  status?: RunStatus | TaskStatus;
  badge?: ReactNode; // shown instead of the status badge or the detail
  tone?: string; // colors the node's edge, e.g. "success", "failed"; defaults to the status
}

const W = 212;
const H = 56;
const GAP_X = 56;
const GAP_Y = 14;

/** Columns by longest path from a root, so every edge points right. Ignores unknown ids. */
export function layout(nodes: DagNode[]): Map<string, { x: number; y: number }> {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const depth = new Map<string, number>();
  const visit = (id: string, seen: Set<string>): number => {
    if (depth.has(id)) return depth.get(id)!;
    if (seen.has(id)) return 0; // a cycle: the API rejects these, so just do not loop
    seen.add(id);
    const deps = byId.get(id)?.dependsOn.filter((d) => byId.has(d)) ?? [];
    const d = deps.length ? Math.max(...deps.map((p) => visit(p, seen) + 1)) : 0;
    depth.set(id, d);
    return d;
  };
  nodes.forEach((n) => visit(n.id, new Set()));
  const rows = new Map<number, number>();
  const out = new Map<string, { x: number; y: number }>();
  for (const n of nodes) {
    const col = depth.get(n.id) ?? 0;
    const row = rows.get(col) ?? 0;
    rows.set(col, row + 1);
    out.set(n.id, { x: col * (W + GAP_X), y: row * (H + GAP_Y) });
  }
  return out;
}

/** A left-to-right graph of tasks or jobs: arrows from what runs first to what waits for it. */
export function DagGraph({
  nodes,
  label,
  selected,
  onSelect,
}: {
  nodes: DagNode[];
  label: string;
  selected?: string | null;
  onSelect?: (id: string | null) => void;
}) {
  const pos = layout(nodes);
  const width = Math.max(...[...pos.values()].map((p) => p.x + W), W);
  const height = Math.max(...[...pos.values()].map((p) => p.y + H), H);
  const edges = nodes.flatMap((n) =>
    n.dependsOn.filter((d) => pos.has(d)).map((d) => ({ from: pos.get(d)!, to: pos.get(n.id)!, key: `${d}>${n.id}` })),
  );
  return (
    <figure className="dag" aria-label={label}>
      <div className="dag__canvas" style={{ width, height }}>
        <svg className="dag__edges" width={width} height={height} aria-hidden="true">
          <defs>
            <marker id="dag-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" orient="auto">
              <path d="M0,0 L8,4 L0,8 z" />
            </marker>
          </defs>
          {edges.map(({ from, to, key }) => {
            const x1 = from.x + W;
            const y1 = from.y + H / 2;
            const x2 = to.x - 2;
            const y2 = to.y + H / 2;
            const mid = (x1 + x2) / 2;
            return (
              <path key={key} d={`M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2},${y2}`} markerEnd="url(#dag-arrow)" />
            );
          })}
        </svg>
        {nodes.map((n) => {
          const p = pos.get(n.id)!;
          const tone = n.tone ?? n.status;
          const cls = `dag__node${tone ? ` dag__node--${tone}` : ""}${selected === n.id ? " is-selected" : ""}`;
          const body = (
            <>
              <span className="dag__label">{n.label}</span>
              {n.badge ??
                (n.status ? <StatusBadge status={n.status} /> : <span className="dag__detail">{n.detail}</span>)}
            </>
          );
          const style = { left: p.x, top: p.y, width: W, height: H };
          return onSelect ? (
            <button
              key={n.id}
              type="button"
              className={cls}
              style={style}
              title={n.detail}
              aria-pressed={selected === n.id}
              onClick={() => onSelect(selected === n.id ? null : n.id)}
            >
              {body}
            </button>
          ) : (
            <div key={n.id} className={cls} style={style} title={n.detail}>
              {body}
            </div>
          );
        })}
      </div>
    </figure>
  );
}
