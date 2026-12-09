// What the command palette offers, and how a query picks from it. Pure: tested by typing, no React.
import {
  CalendarClock,
  Contrast,
  FolderGit2,
  Keyboard,
  LayoutList,
  LogOut,
  Pencil,
  Play,
  Plus,
  type LucideIcon,
} from "lucide-react";
import type { Role } from "../api-access";
import type { Job, Project, Run } from "../types";
import { NAV, type NavIntent } from "../nav";
import type { ThemeChoice } from "../theme";

export type Command = {
  id: string;
  group: "Go to" | "Actions" | "Jobs" | "Projects" | "Recent runs";
  label: string;
  /** Extra words that match but are shown dimmed: a project, a status, a shortcut. */
  hint?: string;
  Icon: LucideIcon;
  /** May return a promise: the palette stays open, showing the error, if it fails. */
  run: () => void | Promise<void>;
};

export type CommandContext = {
  can: (role: Role) => boolean;
  signedIn: boolean;
  go: (path: string, intent?: NavIntent) => void;
  runJob: (job: Job) => Promise<void>;
  setProject: (id: string) => void;
  setTheme: (choice: ThemeChoice) => void;
  showHelp: () => void;
  signOut: () => void;
  jobs: Job[];
  projects: Project[];
  runs: Run[];
};

export function buildCommands(c: CommandContext): Command[] {
  const out: Command[] = NAV.filter((n) => c.can(n.role)).map((n) => ({
    id: `go:${n.to}`,
    group: "Go to",
    label: n.label,
    hint: `g ${n.key}`,
    Icon: n.Icon,
    run: () => c.go(n.to),
  }));
  if (c.can("developer")) {
    out.push(
      { id: "new-run", group: "Actions", label: "New run", Icon: Play, run: () => c.go("/", { open: "new" }) },
      { id: "new-job", group: "Actions", label: "New job", Icon: Plus, run: () => c.go("/jobs", { open: "new" }) },
    );
  }
  for (const choice of ["light", "dark", "system"] as const) {
    const label = `Theme: ${choice === "system" ? "follow the system" : choice}`;
    out.push({ id: `theme:${choice}`, group: "Actions", label, Icon: Contrast, run: () => c.setTheme(choice) });
  }
  out.push({ id: "help", group: "Actions", label: "Keyboard shortcuts", hint: "?", Icon: Keyboard, run: c.showHelp });
  if (c.signedIn) out.push({ id: "sign-out", group: "Actions", label: "Sign out", Icon: LogOut, run: c.signOut });

  const projectName = new Map(c.projects.map((p) => [p.id, p.name]));
  for (const j of c.jobs) {
    const hint = projectName.get(j.project_id) ?? "";
    if (c.can("developer")) {
      out.push(
        { id: `run:${j.id}`, group: "Jobs", label: `Run ${j.name}`, hint, Icon: Play, run: () => c.runJob(j) },
        {
          id: `edit:${j.id}`,
          group: "Jobs",
          label: `Edit ${j.name}`,
          hint,
          Icon: Pencil,
          run: () => c.go("/jobs", { edit: j.id }),
        },
      );
    } else {
      out.push({
        id: `job:${j.id}`,
        group: "Jobs",
        label: j.name,
        hint,
        Icon: CalendarClock,
        run: () => c.go("/jobs"),
      });
    }
  }
  out.push({ id: "project:", group: "Projects", label: "All projects", Icon: FolderGit2, run: () => c.setProject("") });
  for (const p of c.projects) {
    out.push({
      id: `project:${p.id}`,
      group: "Projects",
      label: `Switch to ${p.name}`,
      Icon: FolderGit2,
      run: () => c.setProject(p.id),
    });
  }
  for (const r of c.runs) {
    out.push({
      id: `runs:${r.id}`,
      group: "Recent runs",
      label: `${r.id.slice(0, 12)} ${r.job_name ?? r.steps.map((s) => s.join(" ")).join(", ")}`,
      hint: `${r.status} · ${r.project_name} / ${r.environment_name}`,
      Icon: LayoutList,
      run: () => c.go(`/runs/${r.id}`),
    });
  }
  return out;
}

const RECENT_SHOWN = 5;

/** Commands whose label or hint holds every word of the query; labels that start with it come first.
 * With no query: pages, actions and the latest few runs. */
export function matchCommands(all: Command[], query: string, limit = 40): Command[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) {
    const runs = all.filter((c) => c.group === "Recent runs").slice(0, RECENT_SHOWN);
    return [...all.filter((c) => c.group === "Go to" || c.group === "Actions"), ...runs];
  }
  const scored: [number, Command][] = [];
  for (const c of all) {
    const label = c.label.toLowerCase();
    const text = `${label} ${c.hint ?? ""} ${c.group}`.toLowerCase();
    if (!words.every((w) => text.includes(w))) continue;
    const score = label.startsWith(words[0]) ? 0 : label.includes(words[0]) ? 1 : 2;
    scored.push([score, c]);
  }
  const best = scored
    .sort((a, b) => a[0] - b[0])
    .slice(0, limit)
    .map(([, c]) => c);
  // One heading per group: groups in the order of their best match.
  const groups = [...new Set(best.map((c) => c.group))];
  return groups.flatMap((g) => best.filter((c) => c.group === g));
}
