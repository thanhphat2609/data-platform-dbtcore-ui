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
};

export const NAV: NavItem[] = [
  { to: "/", label: "Runs", Icon: LayoutList, end: true, role: "viewer", key: "r" },
  { to: "/jobs", label: "Jobs", Icon: CalendarClock, end: false, role: "viewer", key: "j" },
  { to: "/lineage", label: "Lineage", Icon: Network, end: false, role: "viewer", key: "l" },
  { to: "/studio", label: "Studio", Icon: Code2, end: false, role: "developer", key: "s" },
  { to: "/projects", label: "Projects", Icon: FolderGit2, end: false, role: "viewer", key: "p" },
  { to: "/connections", label: "Connections", Icon: Database, end: false, role: "viewer", key: "c" },
  { to: "/users", label: "Users", Icon: Users, end: false, role: "admin", key: "u" },
  { to: "/audit", label: "Audit log", Icon: ScrollText, end: false, role: "admin", key: "a" },
  { to: "/settings", label: "Settings", Icon: Settings, end: false, role: "viewer", key: "," },
];

/** What a page is asked to open when reached from the palette: a new form, or a job's editor. */
export type NavIntent = { open?: "new"; edit?: string };
