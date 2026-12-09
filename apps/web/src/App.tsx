import {
  CalendarClock,
  Code2,
  Database,
  FolderGit2,
  LayoutList,
  LogOut,
  Network,
  ScrollText,
  Settings,
  Users,
} from "lucide-react";
import { lazy, Suspense } from "react";
import { BrowserRouter, NavLink, Route, Routes } from "react-router-dom";
import type { Role } from "./api-access";
import { AuthProvider, useAuth } from "./auth";
import { AuditPage } from "./pages/AuditPage";
import { ConnectionsPage } from "./pages/ConnectionsPage";
import { JobsPage } from "./pages/JobsPage";
import { LineagePage } from "./pages/LineagePage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { RunDetailPage } from "./pages/RunDetailPage";
import { RunsPage } from "./pages/RunsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { UsersPage } from "./pages/UsersPage";
import { ProjectProvider, ProjectSwitcher } from "./project";
import { PRODUCT_NAME } from "./brand";

// The Studio carries the code editor: load it only when someone opens it.
const StudioPage = lazy(() => import("./pages/StudioPage").then((m) => ({ default: m.StudioPage })));

const NAV: { to: string; label: string; Icon: typeof Users; end: boolean; role: Role }[] = [
  { to: "/", label: "Runs", Icon: LayoutList, end: true, role: "viewer" },
  { to: "/jobs", label: "Jobs", Icon: CalendarClock, end: false, role: "viewer" },
  { to: "/lineage", label: "Lineage", Icon: Network, end: false, role: "viewer" },
  { to: "/studio", label: "Studio", Icon: Code2, end: false, role: "developer" },
  { to: "/projects", label: "Projects", Icon: FolderGit2, end: false, role: "viewer" },
  { to: "/connections", label: "Connections", Icon: Database, end: false, role: "viewer" },
  { to: "/users", label: "Users", Icon: Users, end: false, role: "admin" },
  { to: "/audit", label: "Audit log", Icon: ScrollText, end: false, role: "admin" },
  { to: "/settings", label: "Settings", Icon: Settings, end: false, role: "viewer" },
];

function Who() {
  const { me, signOut } = useAuth();
  return (
    <div className="who">
      <div className="who__name" title={me.user?.email ?? me.name}>
        {me.user?.name ?? me.name}
      </div>
      <div className="who__role">{me.role}</div>
      {me.kind === "user" && (
        <button className="btn btn--ghost who__out" type="button" onClick={() => void signOut()}>
          <LogOut size={14} aria-hidden="true" />
          Sign out
        </button>
      )}
    </div>
  );
}

function Shell() {
  const { can } = useAuth();
  return (
    <ProjectProvider>
      <div className="shell">
        <nav className="sidebar" aria-label="Main">
          <div className="brand">{PRODUCT_NAME}</div>
          <ProjectSwitcher />
          {NAV.filter((n) => can(n.role)).map(({ to, label, Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) => `nav-item${isActive ? " nav-item--active" : ""}`}
            >
              <Icon size={16} aria-hidden="true" />
              {label}
            </NavLink>
          ))}
          <Who />
        </nav>
        <main className="main">
          <Routes>
            <Route path="/" element={<RunsPage />} />
            <Route path="/runs/:runId" element={<RunDetailPage />} />
            <Route path="/jobs" element={<JobsPage />} />
            <Route path="/lineage" element={<LineagePage />} />
            <Route
              path="/studio"
              element={
                <Suspense fallback={<p className="muted">Loading the Studio…</p>}>
                  <StudioPage />
                </Suspense>
              }
            />
            <Route path="/projects" element={<ProjectsPage />} />
            <Route path="/connections" element={<ConnectionsPage />} />
            {can("admin") && <Route path="/users" element={<UsersPage />} />}
            {can("admin") && <Route path="/audit" element={<AuditPage />} />}
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<p>Page not found.</p>} />
          </Routes>
        </main>
      </div>
    </ProjectProvider>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Shell />
      </AuthProvider>
    </BrowserRouter>
  );
}
