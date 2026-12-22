// The app's pages: the sidebar, the "g" shortcuts and the command palette all read this list.
import {
  CalendarClock,
  Code2,
  Database,
  FolderGit2,
  LayoutList,
  Network,
  ScrollText,
  Settings,
  Users,
} from "lucide-react";
import type { Role } from "./api-access";

export type NavItem = {
  to: string;
  label: string;
  Icon: typeof Users;
  end: boolean;
  role: Role;
  /** Second key of the "g" shortcut: g r opens Runs. */
  key: string;
  group: NavGroup;
};
export type NavGroup = "Develop" | "Orchestrate" | "Set up" | "Account";

// In the order of the work: write models, run them, and set up what both need.
export const NAV: NavItem[] = [
  { to: "/studio", label: "Studio", Icon: Code2, end: false, role: "developer", key: "s", group: "Develop" },
  { to: "/lineage", label: "Lineage", Icon: Network, end: false, role: "viewer", key: "l", group: "Develop" },
  { to: "/", label: "Runs", Icon: LayoutList, end: true, role: "viewer", key: "r", group: "Orchestrate" },
  { to: "/jobs", label: "Jobs", Icon: CalendarClock, end: false, role: "viewer", key: "j", group: "Orchestrate" },
  { to: "/projects", label: "Projects", Icon: FolderGit2, end: false, role: "viewer", key: "p", group: "Set up" },
  { to: "/connections", label: "Connections", Icon: Database, end: false, role: "viewer", key: "c", group: "Set up" },
  { to: "/users", label: "Users", Icon: Users, end: false, role: "admin", key: "u", group: "Account" },
  { to: "/audit", label: "Audit log", Icon: ScrollText, end: false, role: "admin", key: "a", group: "Account" },
  { to: "/settings", label: "Settings", Icon: Settings, end: false, role: "viewer", key: ",", group: "Account" },
];

/** What a page is asked to open when reached from the palette: a new form, or a job's editor. */
export type NavIntent = { open?: "new"; edit?: string };
