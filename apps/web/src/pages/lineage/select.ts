import type { LineageNode } from "../../api";

/** Children of each node (the graph stores parents as depends_on). */
export function childrenOf(nodes: LineageNode[]): Map<string, string[]> {
  const out = new Map<string, string[]>(nodes.map((n) => [n.id, []]));
  for (const n of nodes) for (const p of n.depends_on) out.get(p)?.push(n.id);
  return out;
}

function walk(start: string, next: (id: string) => string[], depth: number): Set<string> {
  const found = new Set<string>();
  let frontier = [start];
  for (let d = 0; frontier.length && d < depth; d++) {
    frontier = frontier.flatMap(next).filter((id) => !found.has(id));
    frontier.forEach((id) => found.add(id));
  }
  return found;
}

const glob = (pattern: string) =>
  new RegExp(`^${pattern.replace(/[.+?^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*")}$`, "i");

function matches(n: LineageNode, method: string): boolean {
  const [kind, value] = method.includes(":") ? method.split(/:(.*)/s) : ["name", method];
  if (kind === "tag") return n.tags.some((t) => glob(value).test(t));
  if (kind === "resource_type" || kind === "type") return n.resource_type === value;
  if (kind === "package") return n.package === value;
  return glob(value).test(n.name) || glob(value).test(n.id);
}

/**
 * Nodes matched by a dbt-style selector: words joined by spaces (union), each optionally with graph
 * operators, e.g. `+customers`, `stg_orders+`, `2+customers+1`, `tag:daily`, `type:seed`, `stg_*`.
 * An empty selector matches everything.
 */
export function selectNodes(nodes: LineageNode[], selector: string): Set<string> {
  const words = selector.trim().split(/\s+/).filter(Boolean);
  if (!words.length) return new Set(nodes.map((n) => n.id));
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const children = childrenOf(nodes);
  const out = new Set<string>();
  for (const word of words) {
    const m = /^(\d*\+)?(.+?)(\+\d*)?$/.exec(word);
    if (!m) continue;
    const up = m[1] ? Number(m[1].slice(0, -1)) || Infinity : 0;
    const down = m[3] ? Number(m[3].slice(1)) || Infinity : 0;
    for (const n of nodes) {
      if (!matches(n, m[2])) continue;
      out.add(n.id);
      if (up) walk(n.id, (id) => byId.get(id)?.depends_on ?? [], up).forEach((id) => out.add(id));
      if (down) walk(n.id, (id) => children.get(id) ?? [], down).forEach((id) => out.add(id));
    }
  }
  return out;
}
