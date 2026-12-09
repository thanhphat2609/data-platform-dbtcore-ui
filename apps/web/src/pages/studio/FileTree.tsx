// The working copy's files as a folder tree. Folders start open down to the dbt project's models.
import { ChevronDown, ChevronRight, FileCode2, FileText, Folder } from "lucide-react";
import { useMemo, useState } from "react";
import type { ChangeKind, StudioFile } from "../../api-studio";

interface Node {
  name: string;
  path: string;
  children: Node[] | null; // null = a file
}

function build(files: StudioFile[]): Node[] {
  const root: Node = { name: "", path: "", children: [] };
  for (const f of files) {
    let at = root;
    const parts = f.path.split("/");
    parts.forEach((name, i) => {
      const path = parts.slice(0, i + 1).join("/");
      const isFile = i === parts.length - 1;
      let next = at.children!.find((c) => c.name === name && (c.children === null) === isFile);
      if (!next) {
        next = { name, path, children: isFile ? null : [] };
        at.children!.push(next);
      }
      at = next;
    });
  }
  const sort = (nodes: Node[]): Node[] =>
    nodes
      .sort((a, b) => Number(a.children === null) - Number(b.children === null) || a.name.localeCompare(b.name))
      .map((n) => (n.children ? { ...n, children: sort(n.children) } : n));
  return sort(root.children!);
}

const MARK: Record<ChangeKind, string> = { added: "A", modified: "M", deleted: "D", renamed: "R" };

interface Props {
  files: StudioFile[];
  changes: Map<string, ChangeKind>;
  selected: string | null;
  openByDefault: string; // e.g. "analytics/models"
  onOpen: (path: string) => void;
}

export function FileTree({ files, changes, selected, openByDefault, onOpen }: Props) {
  const tree = useMemo(() => build(files), [files]);
  const [open, setOpen] = useState<Set<string>>(() => {
    const parts = openByDefault.split("/").filter(Boolean);
    return new Set(parts.map((_, i) => parts.slice(0, i + 1).join("/")));
  });
  const toggle = (path: string) =>
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  const changedBelow = (path: string) => [...changes.keys()].some((p) => p.startsWith(`${path}/`));

  const render = (nodes: Node[], depth: number) =>
    nodes.map((n) => {
      const pad = { paddingInlineStart: `calc(var(--space-sm) + ${depth} * var(--space-md))` };
      if (n.children) {
        const isOpen = open.has(n.path);
        return (
          <li key={n.path} role="treeitem" aria-expanded={isOpen} aria-selected={false}>
            <button type="button" className="tree__row" style={pad} onClick={() => toggle(n.path)}>
              {isOpen ? <ChevronDown size={14} aria-hidden="true" /> : <ChevronRight size={14} aria-hidden="true" />}
              <Folder size={14} aria-hidden="true" />
              <span className="tree__name">{n.name}</span>
              {changedBelow(n.path) && <span className="tree__dot" title="Has changes" />}
            </button>
            {isOpen && <ul role="group">{render(n.children, depth + 1)}</ul>}
          </li>
        );
      }
      const change = changes.get(n.path);
      const Icon = /\.(sql|ya?ml|py)$/.test(n.name) ? FileCode2 : FileText;
      return (
        <li key={n.path} role="treeitem" aria-selected={selected === n.path}>
          <button
            type="button"
            className={`tree__row${selected === n.path ? " tree__row--active" : ""}`}
            style={pad}
            onClick={() => onOpen(n.path)}
            title={n.path}
          >
            <span className="tree__spacer" />
            <Icon size={14} aria-hidden="true" />
            <span className="tree__name">{n.name}</span>
            {change && (
              <span className={`tree__change tree__change--${change}`} title={change}>
                {MARK[change]}
              </span>
            )}
          </button>
        </li>
      );
    });

  return (
    <ul className="tree" role="tree" aria-label="Files">
      {render(tree, 0)}
    </ul>
  );
}
